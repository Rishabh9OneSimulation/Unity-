"""Probe release regressions using synthetic camera observations (no webcam)."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hands.gesture_detector import GestureDetector
from hands.needle_gesture_detector import NeedleGestureDetector
from tracking import tracking_manager as pipeline_module
import test_needle_tracking as fixtures


def observation(gesture="pinch", thumb_depth_noise=0., palm_x=.5):
    hand = fixtures.NeedlePipelineTests.observation(x=palm_x)
    hand["landmarks"] = fixtures.hand_landmarks(gesture)
    for point in hand["landmarks"]:
        point["x"] += palm_x - .5
        point["y"] += .1
        point["pixel_x"] = int(point["x"] * 1280)
        point["pixel_y"] = int(point["y"] * 720)
    hand["landmarks"][4]["z"] += thumb_depth_noise
    return hand


class ProbeReleaseTests(unittest.TestCase):
    def test_one_thumb_depth_spike_does_not_stop_probe(self):
        manager = pipeline_module.TrackingManager()
        reference = pipeline_module.TrackingManager()
        with patch.object(pipeline_module.time, "time", return_value=10.) as clock:
            manager.last_time = reference.last_time = 10.
            for frame in range(12):
                clock.return_value += 1 / 30
                # Only thumb depth changes: palm, finger XY and orientation stay valid.
                noise = .06 if frame == 5 else 0.
                actual = manager.process_frame({
                    label: observation(thumb_depth_noise=noise, palm_x=.5 + frame / 200)
                    for label in ("Left", "Right")})
                expected = reference.process_frame({
                    label: observation(palm_x=.5 + frame / 200)
                    for label in ("Left", "Right")})
                for label in ("Left", "Right"):
                    self.assertTrue(actual[label]["tracked"])
                    self.assertEqual(actual[label]["gesture"], "pinch", (frame, label))
                    for field in ("position", "rotation", "gripPosition"):
                        self.assertEqual(actual[label][field], expected[label][field],
                                         (frame, label, field))

    def test_isolated_open_frames_do_not_release_pinch_or_grab(self):
        for grip in ("pinch", "grab"):
            detector = GestureDetector()
            for _ in range(3):
                self.assertEqual(detector.detect_gesture(fixtures.hand_landmarks(grip), "Left"), grip)
            for _ in range(10):
                self.assertEqual(detector.detect_gesture(fixtures.hand_landmarks("open"), "Left"), grip)
                self.assertEqual(detector.detect_gesture(fixtures.hand_landmarks(grip), "Left"), grip)

    def test_deliberate_open_releases_on_second_observation_and_can_regrip(self):
        for grip in ("pinch", "grab"):
            detector = GestureDetector()
            points = fixtures.hand_landmarks(grip)
            self.assertEqual(detector.detect_gesture(points, "Left"), grip)
            opened = fixtures.hand_landmarks("open")
            self.assertEqual(detector.detect_gesture(opened, "Left"), grip)
            self.assertEqual(detector.detect_gesture(opened, "Left"), "open")
            self.assertEqual(detector.detect_gesture(opened, "Left"), "open")
            for _ in range(3):
                result = detector.detect_gesture(points, "Left")
            self.assertEqual(result, grip)

    def test_open_without_an_established_grip_stays_open(self):
        detector = GestureDetector()
        self.assertEqual(detector.detect_gesture(fixtures.hand_landmarks("open"), "Left"), "open")
        self.assertFalse(detector.probe_release_pending)

    def test_invalid_direct_observation_cancels_release_confirmation(self):
        detector = GestureDetector()
        detector.detect_gesture(fixtures.hand_landmarks(), "Left")
        opened = fixtures.hand_landmarks("open")
        self.assertEqual(detector.detect_gesture(opened, "Left"), "pinch")
        detector.detect_gesture([], "Left")
        self.assertEqual(detector.detect_gesture(opened, "Left"), "pinch")
        self.assertEqual(detector.detect_gesture(opened, "Left"), "open")

    def test_pending_release_keeps_attachment_but_continues_palm_and_wrist_motion(self):
        manager = pipeline_module.TrackingManager()
        reference = pipeline_module.TrackingManager()
        with patch.object(pipeline_module.time, "time", return_value=10.) as clock:
            manager.last_time = reference.last_time = 10.
            for _ in range(5):
                clock.return_value += 1 / 30
                before = manager.process_frame({"Left": observation()})["Left"]
                reference.process_frame({"Left": observation()})
            saved_offset = manager.grip_positions["Left"].offset[:]
            clock.return_value += 1 / 30
            opened = observation("open", palm_x=.52)
            closed = observation(palm_x=.52)
            # Valid palm turn while fingertips transiently look open.
            opened["orientation"]["quaternion"] = closed["orientation"]["quaternion"] = {
                "x": 0., "y": 0., "z": .0871557427, "w": .9961946981}
            actual = manager.process_frame({"Left": opened})["Left"]
            expected = reference.process_frame({"Left": closed})["Left"]
            self.assertTrue(actual["tracked"])
            self.assertEqual(actual["gesture"], "pinch")
            self.assertEqual(manager.grip_positions["Left"].offset, saved_offset)
            for field in ("position", "rotation", "gripPosition"):
                self.assertEqual(actual[field], expected[field], field)
            self.assertNotEqual(actual["position"], before["position"])
            self.assertNotEqual(actual["rotation"], before["rotation"])

    def test_tracking_loss_still_pauses_and_breaks_consecutive_release(self):
        for interruption in ("missing", "held", "invalid_rotation", "clipped"):
            with self.subTest(interruption=interruption):
                manager = pipeline_module.TrackingManager()
                with patch.object(pipeline_module.time, "time", return_value=10.) as clock:
                    manager.last_time = 10.

                    def feed(frame):
                        clock.return_value += 1 / 30
                        return manager.process_frame(frame)

                    feed({"Left": observation()})
                    self.assertEqual(feed({"Left": observation("open")})["Left"]["gesture"], "pinch")
                    broken = observation("open")
                    if interruption == "held":
                        broken["held"] = True
                    elif interruption == "invalid_rotation":
                        broken["orientation"] = None
                    elif interruption == "clipped":
                        broken["landmarks"][4]["x"] = -.02
                    result = feed({} if interruption == "missing" else {"Left": broken})
                    self.assertFalse(result.get("Left", {}).get("tracked", False))
                    self.assertFalse(manager.gesture_detector.probe_release_pending)
                    for _ in range(2):
                        self.assertFalse(feed({"Left": observation("open")})["Left"]["tracked"])
                    recovered = feed({"Left": observation("open")})["Left"]
                    self.assertTrue(recovered["tracked"])
                    self.assertEqual(recovered["gesture"], "pinch")
                    self.assertEqual(feed({"Left": observation("open")})["Left"]["gesture"], "open")

    def test_probe_confirmation_does_not_change_needle_or_unknown_behavior(self):
        detector, needle = GestureDetector(), NeedleGestureDetector()
        detector.detect_gesture(fixtures.hand_landmarks(), "Left")
        detector.detect_gesture(fixtures.hand_landmarks("open"), "Left")
        for frame, gesture in enumerate(("pinch", "open", "pinch", "open", "open", "grab")):
            points = fixtures.hand_landmarks(gesture)
            self.assertEqual(detector.detect_gesture(points, "Right", now=frame / 30),
                             needle.detect(points, now=frame / 30))
        # Other hands must not cancel the probe's pending confirmation.
        self.assertEqual(detector.detect_gesture(fixtures.hand_landmarks("open"), "Left"), "open")
        detector.detect_gesture(fixtures.hand_landmarks(), "Unknown")
        self.assertEqual(detector.detect_gesture(fixtures.hand_landmarks("open"), "Unknown"), "open")


if __name__ == "__main__":
    unittest.main()
