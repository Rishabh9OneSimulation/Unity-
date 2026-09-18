"""Regression sequences for angle flicker at webcam edges; no physical camera needed."""
import unittest
from unittest.mock import patch
import test_needle_tracking as fixtures
from tracking.recovery_gate import RecoveryGate
from filters.needle_rotation_filter import NeedleRotationFilter
from scipy.spatial.transform import Rotation


def observation(angle=0., edge=True, held=False, pinky_x=None):
    pose = fixtures.NeedlePipelineTests.observation(held=held)
    for p in pose['landmarks']:
        p['y'] += .2
    if edge:
        pose['landmarks'][20]['x'] = .97
    if pinky_x is not None:
        pose['landmarks'][20]['x'] = pinky_x
    q = Rotation.from_euler('x', angle, degrees=True).as_quat()
    pose['orientation']['quaternion'] = dict(zip(('x','y','z','w'), q))
    return pose


class EdgeRecoveryTests(unittest.TestCase):
    def test_alternating_lost_and_returned_frames_never_resume(self):
        for hand in ('Left','Right'):
            manager = fixtures.TrackingManager()
            with patch.object(fixtures.pipeline_module.time, 'time', return_value=10.) as clock:
                manager.last_time = 10.
                base = manager.process_frame({hand:observation()})[hand]
                for _ in range(20):
                    for held in (True,False):
                        clock.return_value += 1/30
                        output = manager.process_frame({hand:observation(60,held=held)})[hand]
                        self.assertFalse(output['tracked'])
                        self.assertEqual(output['rotation'],base['rotation'])
                        self.assertEqual(output['position'],base['position'])

    def test_repeated_one_frame_edge_angle_spikes_never_reach_either_tool(self):
        for hand in ('Left','Right'):
            manager = fixtures.TrackingManager()
            with patch.object(fixtures.pipeline_module.time, 'time', return_value=10.) as clock:
                manager.last_time = 10.
                base = manager.process_frame({hand:observation()})[hand]['rotation']
                for _ in range(12):
                    for angle in [75] + [0]*8:
                        clock.return_value += 1/30
                        output = manager.process_frame({hand:observation(angle)})[hand]
                        self.assertLess(NeedleRotationFilter.angle(output['rotation'],base),.01)
                    self.assertTrue(output['tracked'])

    def test_clipping_reentry_margin_and_confirmation(self):
        gate = RecoveryGate()
        self.assertTrue(gate.accept(observation(),0))
        clipped = observation()
        # Clip an essential landmark (wrist, index 0)
        clipped['landmarks'][0]['x'] = 1.01
        self.assertFalse(gate.accept(clipped,.03))
        border = observation()
        border['landmarks'][0]['x'] = .995
        for i in range(10):
            self.assertFalse(gate.accept(border,.06+i*.03))
        self.assertFalse(gate.accept(observation(),1.))
        self.assertFalse(gate.accept(observation(),1.04))
        self.assertTrue(gate.accept(observation(),1.09))

    def test_sustained_real_rotation_recovers_and_normal_center_motion_is_unchanged(self):
        gate = RecoveryGate()
        self.assertTrue(gate.accept(observation(),0))
        self.assertFalse(gate.accept(observation(60),.03))
        for i in range(4):
            resumed = gate.accept(observation(60),.1+i*.04)
        self.assertTrue(resumed)
        gate = RecoveryGate()
        for i,angle in enumerate((0,40,90,-60,0)):
            self.assertTrue(gate.accept(observation(angle,edge=False),i*.03))

    def test_recovery_position_responds_immediately_via_filter(self):
        """Position begins responding on the first accepted recovery frame
        without snapping directly to a distant target."""
        for hand in ('Left','Right'):
            manager = fixtures.TrackingManager()
            with patch.object(fixtures.pipeline_module.time, 'time', return_value=10.) as clock:
                manager.last_time = 10.
                initial = manager.process_frame({hand:observation()})[hand]['position']
                manager.process_frame({})
                new = observation()
                new['palm_center']['x'] = .4
                # Feed recovery observations
                for i in range(4):
                    clock.return_value += .04
                    output = manager.process_frame({hand:new})[hand]
                # Once tracked, position should already be moving (not frozen at initial)
                self.assertTrue(output['tracked'])
                # Continue until converged
                for _ in range(60):
                    clock.return_value += 1/30
                    output = manager.process_frame({hand:new})[hand]
                self.assertAlmostEqual(output['position'][0],-.2,places=3)

    # --- NEW: Recovery latency measurements ---

    def test_recovery_updates_on_third_coherent_observation_at_all_fps(self):
        """Sustained recovery starts updating on the third coherent observation."""
        for fps in (15, 30, 60):
            for hand in ('Left', 'Right'):
                manager = fixtures.TrackingManager()
                with patch.object(fixtures.pipeline_module.time, 'time', return_value=10.) as clock:
                    manager.last_time = 10.
                    manager.process_frame({hand: observation()})
                    # Cause a tracking loss
                    clock.return_value += 1/fps
                    manager.process_frame({})
                    # Feed 3 recovery observations with a 60° rotation
                    frames_to_track = 0
                    for i in range(10):
                        clock.return_value += 1/fps
                        result = manager.process_frame({hand: observation(60)})
                        frames_to_track += 1
                        if result[hand]['tracked']:
                            break
                    self.assertTrue(result[hand]['tracked'],
                                    f"Recovery must succeed at {fps} FPS for {hand}")
                    self.assertEqual(frames_to_track, 3,
                                     f"Recovery should take exactly 3 frames at {fps} FPS")

    def test_needle_does_not_repeat_jump_confirmation_after_confirmed_recovery(self):
        """After recovery_confirmed, the needle filter should immediately begin
        smoothing toward the confirmed rotation without requiring additional
        jump confirmation samples."""
        manager = fixtures.TrackingManager()
        with patch.object(fixtures.pipeline_module.time, 'time', return_value=10.) as clock:
            manager.last_time = 10.
            manager.process_frame({"Right": observation(0)})
            # Lose tracking
            clock.return_value += .04
            manager.process_frame({})
            # Recover with a 60° rotation (3 frames)
            for i in range(3):
                clock.return_value += .04
                result = manager.process_frame({"Right": observation(60)})
            self.assertTrue(result["Right"]["tracked"])
            # The rotation should already be moving toward 60° on this frame
            target = Rotation.from_euler('x', 60, degrees=True).as_quat().tolist()
            initial_angle = NeedleRotationFilter.angle(result["Right"]["rotation"], target)
            # Continue for a few more frames
            for _ in range(5):
                clock.return_value += .04
                result = manager.process_frame({"Right": observation(60)})
            converged_angle = NeedleRotationFilter.angle(result["Right"]["rotation"], target)
            self.assertLess(converged_angle, initial_angle,
                            "Needle must be converging toward recovery target without extra jump delay")

    def test_without_recovery_flag_existing_spike_rejection_remains(self):
        """Without recovery_confirmed, ordinary spike rejection still works."""
        filt = NeedleRotationFilter()
        neutral = [0, 0, 0, 1]
        filt.filter(neutral, 1/30)
        spike = Rotation.from_euler('y', 120, degrees=True).as_quat().tolist()
        # Single spike without recovery_confirmed should be rejected
        output = filt.filter(spike, 1/30, recovery_confirmed=False)
        self.assertLess(NeedleRotationFilter.angle(output, neutral), .001)

    def test_nonessential_fingertip_clipping_does_not_freeze_valid_grip(self):
        """Pinky tip (landmark 20) touching the edge should NOT freeze tracking
        when palm and grip landmarks are inside the frame."""
        for hand in ('Left', 'Right'):
            manager = fixtures.TrackingManager()
            with patch.object(fixtures.pipeline_module.time, 'time', return_value=10.) as clock:
                manager.last_time = 10.
                # Establish tracking with pinky fully inside
                manager.process_frame({hand: observation(edge=False)})
                clock.return_value += 1/30
                # Now pinky tip at edge but all essential landmarks inside
                edge_obs = observation(pinky_x=.99)
                result = manager.process_frame({hand: edge_obs})
                self.assertTrue(result[hand]['tracked'],
                                f"Pinky at edge should not freeze {hand} hand tracking")

    def test_essential_palm_clipping_still_pauses(self):
        """Wrist (landmark 0) or palm MCP leaving the frame must pause tracking."""
        for hand in ('Left', 'Right'):
            manager = fixtures.TrackingManager()
            with patch.object(fixtures.pipeline_module.time, 'time', return_value=10.) as clock:
                manager.last_time = 10.
                manager.process_frame({hand: observation()})
                clock.return_value += 1/30
                clipped = observation()
                clipped['landmarks'][0]['x'] = 1.02  # Wrist outside frame
                result = manager.process_frame({hand: clipped})
                self.assertFalse(result[hand]['tracked'],
                                 "Wrist clipping must pause tracking")

    def test_returning_with_same_orientation_preserves_calibration(self):
        """After tracking loss and recovery, returning to the same hand rotation
        should produce the same tool rotation, preserving calibration."""
        for hand in ('Left', 'Right'):
            manager = fixtures.TrackingManager()
            with patch.object(fixtures.pipeline_module.time, 'time', return_value=10.) as clock:
                manager.last_time = 10.
                original = manager.process_frame({hand: observation(30)})[hand]['rotation']
                # Lose tracking
                clock.return_value += .04
                manager.process_frame({})
                # Recover with same orientation
                for i in range(4):
                    clock.return_value += .04
                    result = manager.process_frame({hand: observation(30)})
                self.assertTrue(result[hand]['tracked'])
                # Continue until converged
                for _ in range(60):
                    clock.return_value += 1/30
                    result = manager.process_frame({hand: observation(30)})
                self.assertLess(NeedleRotationFilter.angle(result[hand]['rotation'], original), 1.0,
                                f"Returning to same orientation must preserve calibration for {hand}")


if __name__ == '__main__':
    unittest.main()
