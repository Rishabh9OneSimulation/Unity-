import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hands.gesture_detector import GestureDetector
from hands.needle_gesture_detector import NeedleGestureDetector
from filters.needle_rotation_filter import NeedleRotationFilter
from filters.rotation_filter import RotationFilter
from filters.position_filter import PositionFilter3D
from calibration.workspace_mapping import WorkspaceMapping
from communication.pose_packet import PosePacket

from tracking import tracking_manager as pipeline_module
TrackingManager = pipeline_module.TrackingManager


def hand_landmarks(gesture="pinch", width=1280, height=720, scale=0.10, rotation=None):
    points = np.array([
        (0, 0, 0), (-.5, -.3, 0), (-.8, -.5, 0), (-1.1, -.6, 0), (-1.4, -.65, 0),
        (-.45, -.95, 0), (-.45, -1.5, 0), (-.4, -1.8, 0), (-.35, -2, 0),
        (0, -1, 0), (.05, -1.6, 0), (.05, -1.95, 0), (.1, -2.2, 0),
        (.35, -.95, 0), (.4, -1.5, 0), (.45, -1.8, 0), (.5, -2, 0),
        (.65, -.82, 0), (.85, -1.3, 0), (1, -1.55, 0), (1.1, -1.8, 0),
    ], dtype=float)
    if gesture == "pinch":
        points[4] = (-.10, -1.75, -.05)
        points[7] = (-.30, -1.65, 0)
        points[8] = (-.14, -1.90, 0)
        points[11] = (.13, -1.75, 0)
        points[12] = (.07, -1.94, 0)
    elif gesture == "grab":
        for mcp in (5, 9, 13, 17):
            points[mcp + 2] = points[mcp] + (0, .1, -.25)
            points[mcp + 3] = points[mcp] + (0, .3, -.3)
    if rotation is not None:
        points = rotation.apply(points)
    points *= scale
    points += (.5, .4 * height / width, 0)
    return [dict(x=x, y=y * width / height, z=z,
                 pixel_x=int(x * width), pixel_y=int(y * width)) for x, y, z in points]


class NeedleGestureTests(unittest.TestCase):
    def test_tripod_immediately_overrides_open_and_grab_history(self):
        for initial in ("open", "grab"):
            detector = GestureDetector()
            for _ in range(5):
                self.assertEqual(detector.detect_gesture(hand_landmarks(initial), "Right"), initial)
            self.assertEqual(detector.detect_gesture(hand_landmarks(), "Right"), "pinch")

    def test_pinch_across_resolution_distance_and_wrist_rotation(self):
        for width, height in ((1280, 720), (640, 480), (1920, 1080)):
            for scale in (.045, .10, .17):
                for angles in ((0, 0, 0), (70, 20, -65), (-60, 75, 140), (180, 0, 0)):
                    with self.subTest(size=(width, height), scale=scale, angles=angles):
                        landmarks = hand_landmarks(width=width, height=height, scale=scale,
                                                   rotation=Rotation.from_euler("xyz", angles, degrees=True))
                        self.assertEqual(NeedleGestureDetector().detect(landmarks, width, height), "pinch")

    def test_projected_tripod_tolerates_moderate_depth_noise(self):
        landmarks = hand_landmarks()
        landmarks[4]["z"] += .060
        self.assertEqual(NeedleGestureDetector().detect(landmarks), "pinch")
        landmarks[4]["z"] += .2
        self.assertNotEqual(NeedleGestureDetector().detect(landmarks), "pinch",
                            "unbounded depth separation must not count as fingertip contact")

    def test_one_open_frame_does_not_drop_pinch_but_deliberate_open_releases(self):
        detector = NeedleGestureDetector()
        self.assertEqual(detector.detect(hand_landmarks(), now=0), "pinch")
        self.assertEqual(detector.detect(hand_landmarks("open"), now=.03), "pinch")
        self.assertEqual(detector.detect(hand_landmarks(), now=.06), "pinch")
        self.assertEqual(detector.detect(hand_landmarks("open"), now=.09), "pinch")
        self.assertEqual(detector.detect(hand_landmarks("open"), now=.12), "open")
        self.assertEqual(detector.detect(hand_landmarks(), now=.15), "pinch")

    def test_missing_and_nonfinite_landmarks_are_not_contact(self):
        detector = NeedleGestureDetector()
        detector.detect(hand_landmarks())
        self.assertEqual(detector.detect([]), "neutral")
        points = hand_landmarks()
        points[4]["x"] = math.nan
        self.assertEqual(detector.detect(points), "neutral")

    def test_right_detector_does_not_change_left_gesture_history(self):
        detector, reference = GestureDetector(), GestureDetector()
        for gesture in ("open", "pinch", "pinch", "grab", "grab", "open") * 4:
            points = hand_landmarks(gesture)
            self.assertEqual(detector.detect_gesture(points, "Left"), reference.detect_gesture(points, "Left"))
            for _ in range(5):
                detector.detect_gesture(hand_landmarks(), "Right")
            self.assertEqual(detector.history["Left"], reference.history["Left"])


class NeedleSmoothingTests(unittest.TestCase):
    def test_stationary_tremor_reduced_more_than_existing_filter(self):
        needle, legacy = NeedleRotationFilter(), RotationFilter()
        base = Rotation.from_euler("xyz", (25, -42, 66), degrees=True)
        needle.filter(base.as_quat(), 1 / 30)
        legacy.filter(base.as_quat().tolist())
        errors, old_errors = [], []
        for i in range(120):
            sample = (Rotation.from_euler("z", 2 if i % 2 else -2, degrees=True) * base).as_quat()
            filtered = needle.filter(sample, 1 / 30)
            old = legacy.filter(sample.tolist())
            errors.append(NeedleRotationFilter.angle(filtered, base.as_quat()))
            old_errors.append(NeedleRotationFilter.angle(old, base.as_quat()))
        self.assertLess(np.mean(errors[20:]), np.mean(old_errors[20:]) * .75)

    def test_real_turns_converge_without_changing_axes_or_neutral(self):
        for axis in ("x", "y", "z"):
            for fps in (15, 30, 60):
                smoothing = NeedleRotationFilter()
                neutral = Rotation.from_euler("xyz", (20, -40, 60), degrees=True)
                smoothing.filter(neutral.as_quat(), 1 / fps)
                for angle in (45, -45, 0) * 3:
                    target = (Rotation.from_euler(axis, angle, degrees=True) * neutral).as_quat()
                    for _ in range(fps):
                        output = smoothing.filter(target, 1 / fps)
                    self.assertLess(smoothing.angle(output, target), .01)

    def test_large_one_frame_flip_is_rejected_and_confirmed_turn_is_followed(self):
        smoothing = NeedleRotationFilter()
        neutral = [0, 0, 0, 1]
        flip = Rotation.from_euler("y", 150, degrees=True).as_quat()
        smoothing.filter(neutral, 1 / 30)
        self.assertLess(smoothing.angle(smoothing.filter(flip, 1 / 30), neutral), .001)
        self.assertLess(smoothing.angle(smoothing.filter(neutral, 1 / 30), neutral), .001)
        smoothing.filter(flip, 1 / 30)
        for _ in range(9):
            output = smoothing.filter(flip, 1 / 30)
        self.assertLess(smoothing.angle(output, flip), 1)

    def test_moderate_single_frame_angle_spikes_do_not_move_needle(self):
        for degrees in (8, 20, 40, 60):
            smoothing = NeedleRotationFilter()
            neutral = Rotation.from_euler("xyz", (25, -40, 70), degrees=True).as_quat()
            spike = (Rotation.from_euler("y", degrees, degrees=True) * Rotation.from_quat(neutral)).as_quat()
            for sample in [neutral] * 5 + [spike] + [neutral] * 5:
                output = smoothing.filter(sample, 1 / 30)
                self.assertLess(smoothing.angle(output, neutral), .001)

    def test_two_frame_large_flip_does_not_escape_confirmation(self):
        for degrees in (20, 40, 110):
            smoothing = NeedleRotationFilter()
            neutral = [0, 0, 0, 1]
            spike = Rotation.from_euler("x", degrees, degrees=True).as_quat()
            for sample in [neutral] * 5 + [spike] * 2 + [neutral] * 5:
                output = smoothing.filter(sample, 1 / 30)
                self.assertLess(smoothing.angle(output, neutral), .001)

    def test_continuous_wrist_motion_is_not_mistaken_for_a_spike(self):
        smoothing = NeedleRotationFilter()
        smoothing.filter([0, 0, 0, 1], 1 / 30)
        for degrees in range(6, 181, 6):
            target = Rotation.from_euler("z", degrees, degrees=True).as_quat()
            output = smoothing.filter(target, 1 / 30)
            self.assertLess(smoothing.angle(output, target), 20)

    def test_pause_retains_history_but_allows_a_new_sustained_pose(self):
        smoothing = NeedleRotationFilter()
        smoothing.filter([0, 0, 0, 1], 1 / 30)
        target = Rotation.from_euler("xyz", (45, -60, 75), degrees=True).as_quat()
        for _ in range(10):
            smoothing.pause()
        for _ in range(30):
            output = smoothing.filter(target, 1 / 30)
        self.assertLess(smoothing.angle(output, target), .01)

    def test_quaternion_sign_invalid_input_and_recovery(self):
        smoothing = NeedleRotationFilter()
        q = Rotation.from_euler("xyz", (30, 60, -10), degrees=True).as_quat()
        smoothing.filter(q, 1 / 30)
        self.assertLess(smoothing.angle(smoothing.filter(-q, 1 / 30), q), .001)
        self.assertIsNone(smoothing.filter([0, 0, 0, 0], 1 / 30))
        self.assertIsNone(smoothing.filter([math.nan, 0, 0, 1], 1 / 30))
        smoothing.reset()
        neutral = [0, 0, 0, 1]
        self.assertEqual(smoothing.filter(neutral, 1 / 30), neutral)


class NeedlePipelineTests(unittest.TestCase):
    @staticmethod
    def observation(x=.65, held=False, orientation=True):
        points = hand_landmarks()
        for point in points:
            point["y"] += .1
            point["pixel_y"] += 72
        return dict(landmarks=points, held=held, confidence=.95,
                    palm_center=dict(x=x, y=.5, z=.1, pixel_x=int(x * 1280), pixel_y=360, palm_scale=.108),
                    orientation={"quaternion": dict(x=0, y=0, z=0, w=1)} if orientation else None)

    def test_held_hands_pause_and_invalid_right_pose_pauses_only_needle(self):
        for held, valid in ((True, True), (False, False)):
            manager = TrackingManager()
            result = manager.process_frame({"Left": self.observation(.35, held),
                                            "Right": self.observation(.65, held, valid)})
            payload = PosePacket.create_payload(result)
            self.assertEqual(payload["leftHand"]["tracked"], not held)
            self.assertFalse(payload["rightHand"]["tracked"])
            self.assertEqual(payload["rightGesture"], "none")
        with patch.object(pipeline_module.time, "time", return_value=10.) as clock:
            for _ in range(4):
                result = manager.process_frame({"Right": self.observation()})
                clock.return_value += .04
        self.assertTrue(result["Right"]["tracked"])
        self.assertEqual(result["Right"]["gesture"], "pinch")

    def test_dropout_does_not_let_noisy_first_return_bypass_spike_filter(self):
        manager = TrackingManager()
        neutral = self.observation()
        for _ in range(5):
            manager.process_frame({"Right": neutral})
        for missing in ({"Right": self.observation(held=True)}, {}):
            manager.process_frame(missing)
            noisy = self.observation()
            q = Rotation.from_euler("z", 55, degrees=True).as_quat().tolist()
            noisy["orientation"]["quaternion"] = dict(zip(("x", "y", "z", "w"), q))
            result = manager.process_frame({"Right": noisy})
            self.assertLess(NeedleRotationFilter.angle(result["Right"]["rotation"], [0, 0, 0, 1]), .001)
            result = manager.process_frame({"Right": neutral})
            self.assertLess(NeedleRotationFilter.angle(result["Right"]["rotation"], [0, 0, 0, 1]), .001)

    def test_hands_approach_without_minimum_gap_or_position_offset(self):
        manager = TrackingManager()
        with patch.object(pipeline_module.time, "time", return_value=10.0) as clock:
            manager.last_time = 10.0
            gaps = []
            for distance in (.25, .15, .08, .01, 0):
                for _ in range(60):
                    clock.return_value += 1 / 30
                    result = manager.process_frame({"Left": self.observation(.5 - distance),
                                                    "Right": self.observation(.5 + distance)})
                gaps.append(abs(result["Right"]["position"][0] - result["Left"]["position"][0]))
                self.assertEqual(result["Right"]["gesture"], "pinch")
            self.assertTrue(all(a > b for a, b in zip(gaps, gaps[1:])))
            self.assertLess(gaps[-1], .001)

    def test_probe_output_matches_original_filters_and_mapping(self):
        manager = TrackingManager()
        original_gesture, original_rotation = GestureDetector(), RotationFilter()
        original_position, mapper = PositionFilter3D(), WorkspaceMapping()
        with patch.object(pipeline_module.time, "time", return_value=10.0) as clock:
            manager.last_time = 10.0
            for i in range(60):
                clock.return_value += 1 / 30
                left = self.observation(.25 + i / 200)
                left["landmarks"] = hand_landmarks(("pinch", "open", "grab")[i % 3])
                q = Rotation.from_euler("xyz", (i, -i, 2 * i), degrees=True).as_quat().tolist()
                left["orientation"]["quaternion"] = dict(zip(("x", "y", "z", "w"), q))
                result = manager.process_frame({"Left": left, "Right": self.observation(held=i % 7 == 0)})["Left"]
                self.assertEqual(result["gesture"], original_gesture.detect_gesture(left["landmarks"], "Left"))
                self.assertEqual(result["rotation"], original_rotation.filter(q))
                self.assertEqual(result["position"], original_position.filter(mapper.map_point(left["palm_center"]), 1 / 30))

    def test_camera_bounds_reach_packet_and_held_observations_do_not_move_filters(self):
        for label, field in (("Left", "leftHand"), ("Right", "rightHand")):
            manager = TrackingManager()
            observation = self.observation()
            initial = manager.process_frame({label: observation})
            rotation = initial[label]["rotation"]
            observation["landmarks"][4]["x"] = -.02
            output = manager.process_frame({label: observation})
            packet = PosePacket.create_payload(output)
            self.assertEqual(packet[field]["imageBounds"][0], -.02)
            self.assertFalse(packet[field]["tracked"], "clipped hand must not drive a tool")
            for _ in range(5):
                paused = manager.process_frame({label: self.observation(held=True)})
                self.assertFalse(PosePacket.create_payload(paused)[field]["tracked"])
            with patch.object(pipeline_module.time, "time", return_value=100.) as clock:
                for _ in range(4):
                    resumed = manager.process_frame({label: self.observation()})
                    clock.return_value += .04
            self.assertTrue(resumed[label]["tracked"])
            self.assertLess(NeedleRotationFilter.angle(rotation, resumed[label]["rotation"]), .01)


if __name__ == "__main__":
    unittest.main()
