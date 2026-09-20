"""Attachment regression checks; no webcam required."""
import copy
import json
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

import numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hands.grip_position import GripPosition
from hands.palm_pose import PalmPose
from hands.hand_orientation import HandOrientation
from calibration.workspace_mapping import WorkspaceMapping
from communication.pose_packet import PosePacket
from tracking import tracking_manager as pipeline_module
from test_needle_tracking import hand_landmarks


def observation(label, target_x=.5, target_y=.5, width=1280, height=720):
    # Fingers face each other while the two palm centers stay separated.
    turn = Rotation.from_euler('z', 90 if label == 'Left' else -90, degrees=True)
    points = hand_landmarks(rotation=turn, width=width, height=height)
    center = GripPosition.center(points, label)
    dx, dy = target_x - center['x'], target_y - center['y']
    for p in points:
        p['x'] += dx
        p['y'] += dy
        p['pixel_x'] = int(p['x'] * width)
        p['pixel_y'] = int(p['y'] * height)
    return dict(landmarks=points, held=False, confidence=.95,
                palm_center=PalmPose().compute_palm_center(points, label, width, height),
                orientation=HandOrientation().compute_orientation(points, label, width, height))


class GripPositionTests(unittest.TestCase):
    def test_grip_points_meet_with_separated_palms(self):
        manager = pipeline_module.TrackingManager()
        with patch.object(pipeline_module.time, 'time', return_value=10.) as clock:
            manager.last_time = 10.
            for _ in range(30):
                clock.return_value += 1 / 30
                result = manager.process_frame({label: observation(label) for label in ('Left', 'Right')})
        self.assertGreater(abs(result['Left']['position'][0] - result['Right']['position'][0]), .25)
        for label in ('Left', 'Right'):
            self.assertTrue(result[label]['tracked'])
            self.assertEqual(result[label]['gesture'], 'pinch')
            np.testing.assert_allclose(result[label]['gripPosition'][:2], [0, 0], atol=.0002)
            self.assertEqual(result[label]['gripPosition'][2], result[label]['position'][2])

    def test_full_pipeline_keeps_all_legacy_outputs_identical(self):
        changed = pipeline_module.TrackingManager()
        baseline = pipeline_module.TrackingManager()
        baseline.grip_positions = {label: Mock(update=Mock(return_value=None))
                                   for label in ('Left', 'Right')}
        with patch.object(pipeline_module.time, 'time', return_value=10.) as clock:
            changed.last_time = baseline.last_time = 10.
            for i in range(100):
                clock.return_value += 1 / 30
                frame = {label: observation(label, .5 + .05 * math.sin(i / 10))
                         for label in ('Left', 'Right')}
                if i % 17 == 0:
                    frame['Right']['held'] = True
                expected = baseline.process_frame(copy.deepcopy(frame))
                actual = changed.process_frame(copy.deepcopy(frame))
                for label in ('Left', 'Right'):
                    expected[label].pop('gripPosition', None)
                    actual[label].pop('gripPosition', None)
                self.assertEqual(actual, expected)

    def test_translation_gain_and_depth_are_unchanged(self):
        mapper = WorkspaceMapping(scale_x=1.7, scale_y=2.3, scale_z=1.4)
        for label in ('Left', 'Right'):
            grip = GripPosition(label)
            hand = observation(label, .45, .55)
            for _ in range(20):
                palm = mapper.map_point(hand['palm_center'])
                first = grip.update(hand['landmarks'], hand['palm_center'], palm, mapper, 'pinch', 1/30)
            shifted = copy.deepcopy(hand)
            for p in shifted['landmarks']:
                p['x'] += .05
                p['y'] -= .03
                p['z'] += 99  # Never use unreliable fingertip depth for workspace height.
            shifted['palm_center']['x'] += .05
            shifted['palm_center']['y'] -= .03
            shifted['palm_center']['z'] += .1
            palm = mapper.map_point(shifted['palm_center'])
            second = grip.update(shifted['landmarks'], shifted['palm_center'], palm, mapper, 'pinch', 1/30)
            np.testing.assert_allclose(np.array(second) - first, [.085, .069, -.14], atol=.0002)
            self.assertEqual(second[2], palm[2])

    def test_fixed_attachment_definition_across_grab_pinch_and_neutral(self):
        for label in ('Left', 'Right'):
            hand, mapper, grip = observation(label), WorkspaceMapping(), GripPosition(label)
            palm = mapper.map_point(hand['palm_center'])
            first = grip.update(hand['landmarks'], hand['palm_center'], palm, mapper, 'pinch', 1/30)
            for gesture in ('grab', 'neutral', 'pinch', 'grab'):
                self.assertEqual(first, grip.update(hand['landmarks'], hand['palm_center'], palm, mapper, gesture, 1/30))

    def test_open_hand_does_not_relearn_spread_fingers(self):
        hand, mapper, grip = observation('Right'), WorkspaceMapping(), GripPosition('Right')
        palm = mapper.map_point(hand['palm_center'])
        first = grip.update(hand['landmarks'], hand['palm_center'], palm, mapper, 'pinch', 1/30)
        opened = copy.deepcopy(hand['landmarks'])
        for i in (4, 7, 8, 11, 12):
            opened[i]['x'] += .15
        for _ in range(30):
            self.assertEqual(first, grip.update(opened, hand['palm_center'], palm, mapper, 'open', 1/30))
        self.assertEqual(first, grip.update(hand['landmarks'], hand['palm_center'], palm, mapper, 'pinch', 1/30))

    def test_single_fingertip_spike_is_rejected_even_after_pause(self):
        for paused in (False, True):
            hand, mapper, grip = observation('Right'), WorkspaceMapping(), GripPosition('Right')
            palm = mapper.map_point(hand['palm_center'])
            for _ in range(10):
                first = grip.update(hand['landmarks'], hand['palm_center'], palm, mapper, 'pinch', 1/30)
            if paused:
                grip.pause()
            spike = copy.deepcopy(hand['landmarks'])
            spike[4]['x'] += .2
            self.assertEqual(first, grip.update(spike, hand['palm_center'], palm, mapper, 'pinch', 1/30))
            self.assertEqual(first, grip.update(hand['landmarks'], hand['palm_center'], palm, mapper, 'pinch', 1/30))

    def test_held_observations_do_not_move_grip_filters(self):
        manager = pipeline_module.TrackingManager()
        first = manager.process_frame({'Right': observation('Right')})['Right']
        saved = manager.grip_positions['Right'].offset[:]
        held = observation('Right', .7)
        held['held'] = True
        for _ in range(5):
            result = manager.process_frame({'Right': held})['Right']
            self.assertFalse(result['tracked'])
            self.assertEqual(saved, manager.grip_positions['Right'].offset)
            self.assertEqual(first['gripPosition'], result['gripPosition'])

    def test_packet_extension_is_optional_and_json_serializable(self):
        hand = dict(tracked=True, position=[.2, .3, .4], rotation=[0, 0, 0, 1], gesture='pinch')
        old = PosePacket.create_payload({'Left': hand})['leftHand']
        self.assertNotIn('gripPosition', old)
        hand['gripPosition'] = [.01, .02, .4]
        new = json.loads(json.dumps(PosePacket.create_payload({'Left': hand})))['leftHand']
        self.assertEqual(new.pop('gripPosition'), [.01, .02, .4])
        self.assertEqual(old, new)

    def test_invalid_fingers_do_not_poison_attachment_filter(self):
        hand, mapper, grip = observation('Right'), WorkspaceMapping(), GripPosition('Right')
        palm = mapper.map_point(hand['palm_center'])
        first = grip.update(hand['landmarks'], hand['palm_center'], palm, mapper, 'pinch', 1/30)
        invalid = copy.deepcopy(hand['landmarks'])
        invalid[4]['x'] = float('nan')
        self.assertIsNone(grip.update(invalid, hand['palm_center'], palm, mapper, 'pinch', 1/30))
        self.assertEqual(first, grip.update(hand['landmarks'], hand['palm_center'], palm, mapper, 'pinch', 1/30))

    def test_attachment_definitions_use_distinct_tool_grips(self):
        points = hand_landmarks()
        for axis in ('x', 'y'):
            needle = .5 * points[4][axis] + .25 * points[8][axis] + .25 * points[12][axis]
            probe = .5 * points[4][axis] + .125 * sum(points[i][axis] for i in (7, 8, 11, 12))
            self.assertAlmostEqual(GripPosition.center(points, 'Right')[axis], needle)
            self.assertAlmostEqual(GripPosition.center(points, 'Left')[axis], probe)


if __name__ == '__main__':
    unittest.main()
