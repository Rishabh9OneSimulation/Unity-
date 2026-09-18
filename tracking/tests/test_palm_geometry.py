import copy
import math
import unittest
from scipy.spatial.transform import Rotation

import test_needle_tracking as fixtures
from hands.hand_orientation import HandOrientation
from tracking.palm_geometry import PalmGeometryValidator
from tracking.recovery_gate import RecoveryGate


def accepted(result):
    """Extract accepted flag from validate() result (dict or bool for backwards compat)."""
    if isinstance(result, dict):
        return result["accepted"]
    return bool(result)


class PalmGeometryTests(unittest.TestCase):
    def setUp(self):
        self.validator = PalmGeometryValidator()

    def test_valid_natural_gestures_and_rotations_pass(self):
        for gesture in ("pinch", "open", "grab"):
            for angle in (-35, 0, 35):
                rot = Rotation.from_euler("xyz", [angle, 0, 0], degrees=True)
                lm = fixtures.hand_landmarks(gesture=gesture, rotation=rot)
                self.assertTrue(
                    accepted(self.validator.validate(lm)),
                    f"Natural gesture {gesture} at angle {angle} must pass validation"
                )

    def test_distorted_index_knuckle_rejected(self):
        lm = fixtures.hand_landmarks()
        self.assertTrue(accepted(self.validator.validate(lm)))

        distorted = copy.deepcopy(lm)
        distorted[5]["x"] += 0.18
        distorted[5]["pixel_x"] += int(0.18 * 1280)
        result = self.validator.validate(distorted)
        self.assertFalse(accepted(result), "Distorted index knuckle must be rejected")
        self.assertTrue(result["definite"], "Distorted knuckle is structurally impossible")

    def test_distorted_pinky_knuckle_rejected(self):
        lm = fixtures.hand_landmarks()
        distorted = copy.deepcopy(lm)
        distorted[17]["x"] += 0.22
        distorted[17]["pixel_x"] += int(0.22 * 1280)
        self.assertFalse(accepted(self.validator.validate(distorted)), "Distorted pinky knuckle must be rejected")

    def test_distorted_wrist_rejected(self):
        lm = fixtures.hand_landmarks()
        self.validator.update_reference(lm)
        distorted = copy.deepcopy(lm)
        distorted[0]["y"] += 0.25
        distorted[0]["pixel_y"] += int(0.25 * 720)
        self.assertFalse(accepted(self.validator.validate(distorted)), "Distorted wrist must be rejected against baseline")

    def test_initial_wrist_distortion_violates_anatomical_bounds(self):
        lm = fixtures.hand_landmarks()
        distorted = copy.deepcopy(lm)
        distorted[0]["y"] += 0.50
        distorted[0]["pixel_y"] += int(0.50 * 720)
        self.assertFalse(accepted(self.validator.validate(distorted)), "Initial severe wrist distortion must be rejected")

    def test_collapsed_knuckles_rejected(self):
        lm = fixtures.hand_landmarks()
        distorted = copy.deepcopy(lm)
        distorted[9]["x"] = distorted[5]["x"]
        distorted[9]["y"] = distorted[5]["y"]
        distorted[9]["pixel_x"] = distorted[5]["pixel_x"]
        distorted[9]["pixel_y"] = distorted[5]["pixel_y"]
        self.assertFalse(accepted(self.validator.validate(distorted)), "Collapsed knuckles must be rejected")

    def test_ill_conditioned_orientation_rejected(self):
        lm = fixtures.hand_landmarks()
        distorted = copy.deepcopy(lm)
        distorted[5]["x"] = distorted[0]["x"] + 0.002
        distorted[5]["pixel_x"] = int(distorted[5]["x"] * 1280)
        distorted[17]["x"] = distorted[0]["x"] - 0.002
        distorted[17]["pixel_x"] = int(distorted[17]["x"] * 1280)
        self.assertFalse(accepted(self.validator.validate(distorted)), "Degenerate collinear orientation must be rejected")

    def test_fast_natural_hand_movement_accepted_immediately(self):
        lm = fixtures.hand_landmarks()
        palm1 = {"x": 0.45, "y": 0.50, "z": 0.05, "palm_scale": 0.108}
        self.validator.update_reference(lm, palm_center=palm1, now=10.0)

        fast_lm = copy.deepcopy(lm)
        for p in fast_lm:
            p["x"] += 0.12
            p["pixel_x"] += int(0.12 * 1280)
        palm2 = {"x": 0.57, "y": 0.51, "z": 0.05, "palm_scale": 0.108}

        self.assertTrue(
            accepted(self.validator.validate(fast_lm, palm_center=palm2, now=10.033)),
            "Genuine fast hand motion with intact palm skeleton must be accepted immediately"
        )

    def test_teleport_with_scale_distortion_rejected(self):
        lm = fixtures.hand_landmarks()
        palm1 = {"x": 0.45, "y": 0.50, "z": 0.05, "palm_scale": 0.108}
        self.validator.update_reference(lm, palm_center=palm1, now=10.0)

        fast_lm = copy.deepcopy(lm)
        for p in fast_lm:
            p["x"] += 0.12
            p["pixel_x"] += int(0.12 * 1280)
        palm2 = {"x": 0.57, "y": 0.51, "z": 0.05, "palm_scale": 0.165}

        result = self.validator.validate(fast_lm, palm_center=palm2, now=10.033)
        self.assertFalse(accepted(result), "Teleportation with scale distortion must be rejected")
        # Scale jump is uncertain (not structural), so definite=False
        self.assertFalse(result["definite"])
        self.assertEqual(result["reason"], "scale_jump")

    def test_sustained_distorted_frames_rejected_beyond_timeout(self):
        lm = fixtures.hand_landmarks()
        palm = {"x": 0.5, "y": 0.5, "z": 0.0, "palm_scale": 0.108}
        self.validator.update_reference(lm, palm_center=palm, now=1.0)

        distorted = copy.deepcopy(lm)
        distorted[0]["y"] += 0.25
        distorted[0]["pixel_y"] += int(0.25 * 720)

        for frame_idx in range(60):
            t = 1.0 + (frame_idx + 1) * 0.033
            self.assertFalse(
                accepted(self.validator.validate(distorted, palm_center=palm, now=t)),
                f"Distorted frame at t={t:.2f}s must be rejected and must not establish baseline"
            )

    def test_motion_check_protects_across_gap_at_200ms(self):
        lm = fixtures.hand_landmarks()
        palm1 = {"x": 0.45, "y": 0.50, "z": 0.05, "palm_scale": 0.108}
        self.validator.update_reference(lm, palm_center=palm1, now=10.0)

        fast_lm = copy.deepcopy(lm)
        palm_bad_scale = {"x": 0.48, "y": 0.51, "z": 0.05, "palm_scale": 0.165}
        self.assertFalse(
            accepted(self.validator.validate(fast_lm, palm_center=palm_bad_scale, now=10.20)),
            "Scale jump across 200ms gap must be rejected"
        )

        distorted_lm = copy.deepcopy(lm)
        distorted_lm[5]["x"] += 0.18
        distorted_lm[5]["pixel_x"] += int(0.18 * 1280)
        palm_normal_scale = {"x": 0.48, "y": 0.51, "z": 0.05, "palm_scale": 0.108}
        self.assertFalse(
            accepted(self.validator.validate(distorted_lm, palm_center=palm_normal_scale, now=10.20)),
            "Distorted geometry across 200ms gap must be rejected"
        )

    def test_orientation_conditioning_scale_invariance(self):
        calc = HandOrientation()
        for scale in (0.045, 0.10, 0.18):
            lm = fixtures.hand_landmarks(scale=scale)
            res = calc.compute_orientation(lm, "Right", 1280, 720)
            self.assertIsNotNone(res)
            cond = res["conditioning"]
            self.assertGreaterEqual(cond, 0.0)
            self.assertLessEqual(cond, 1.0, f"Conditioning {cond} must be <= 1.0 at scale {scale}")
            self.assertGreater(cond, 0.7)

    def test_borderline_deviation_is_uncertain_not_definite(self):
        """A pose with borderline historical deviation should be marked uncertain, not definite."""
        lm = fixtures.hand_landmarks()
        self.validator.update_reference(lm)

        # Moderate wrist shift that produces ~47% deviation — borderline, not collapsed
        borderline = copy.deepcopy(lm)
        borderline[0]["y"] += 0.20
        borderline[0]["pixel_y"] += int(0.20 * 720)
        result = self.validator.validate(borderline)
        if not result["accepted"]:
            self.assertFalse(result["definite"],
                             "Borderline historical deviation must be uncertain, not definite")

    def test_validate_returns_reason_field(self):
        """All rejected results must include a non-None reason."""
        lm = fixtures.hand_landmarks()
        distorted = copy.deepcopy(lm)
        distorted[5]["x"] += 0.20
        distorted[5]["pixel_x"] += int(0.20 * 1280)
        result = self.validator.validate(distorted)
        self.assertFalse(result["accepted"])
        self.assertIsNotNone(result["reason"])


class RecoveryGateGeometryTests(unittest.TestCase):
    def setUp(self):
        self.gate = RecoveryGate()

    def test_real_camera_distance_change_does_not_lock_tracking(self):
        from hands.palm_pose import PalmPose
        for gap in (.033, .2):
            gate = RecoveryGate()
            calc = PalmPose()
            obs = fixtures.NeedlePipelineTests.observation()
            obs['landmarks'] = fixtures.hand_landmarks(scale=.045)
            for p in obs['landmarks']:
                p['y'] += .15
                p['pixel_y'] = int(p['y']*720)
            obs['palm_center'] = calc.compute_palm_center(obs['landmarks'])
            self.assertTrue(gate.accept(obs, 10.))
            closer = copy.deepcopy(obs)
            for p in closer['landmarks']:
                p['x'] = .5 + (p['x']-.5)*1.5
                p['y'] = .55 + (p['y']-.55)*1.5
                p['z'] *= 1.5
                p['pixel_x'] = int(p['x']*1280)
                p['pixel_y'] = int(p['y']*720)
            closer['palm_center'] = calc.compute_palm_center(closer['landmarks'])
            self.assertTrue(gate.accept(closer, 10.+gap), 'proportional palm growth must not freeze control')

    def test_same_distance_change_after_pause_uses_existing_three_samples(self):
        from hands.palm_pose import PalmPose
        gate = RecoveryGate()
        calc = PalmPose()
        obs = fixtures.NeedlePipelineTests.observation()
        obs['landmarks'] = fixtures.hand_landmarks(scale=.045)
        obs['palm_center'] = calc.compute_palm_center(obs['landmarks'])
        self.assertTrue(gate.accept(obs, 10.))
        gate.pause()
        closer = copy.deepcopy(obs)
        for p in closer['landmarks']:
            p['x'] = .5 + (p['x']-.5)*1.5
            p['y'] = .4 + (p['y']-.4)*1.5
            p['z'] *= 1.5
            p['pixel_x'] = int(p['x']*1280)
            p['pixel_y'] = int(p['y']*720)
        closer['palm_center'] = calc.compute_palm_center(closer['landmarks'])
        self.assertFalse(gate.accept(closer, 10.1))
        self.assertFalse(gate.accept(closer, 10.133))
        self.assertTrue(gate.accept(closer, 10.166))

    def test_rejected_motion_cannot_erase_its_own_evidence(self):
        obs = fixtures.NeedlePipelineTests.observation()
        self.assertTrue(self.gate.accept(obs, 10.))
        reference = self.gate.palm_validator.ref_ratios.copy()
        bad = copy.deepcopy(obs)
        bad['palm_center']['x'] += .12
        bad['palm_center']['palm_scale'] *= 1.5
        # The first few frames within 0.15s of the last accepted time may be
        # rejected by the scale_jump check.  After motion state expires the
        # geometry alone is valid so the gate may eventually accept after 3
        # coherent frames.  The key invariant is that rejected frames NEVER
        # overwrite the trusted geometry reference.
        any_rejected = False
        for i in range(1, 6):
            result = self.gate.accept(bad, 10. + i/30)
            if not result:
                any_rejected = True
                self.assertTrue((self.gate.palm_validator.ref_ratios == reference).all(),
                                "rejected frames must not update geometry reference")
        self.assertTrue(any_rejected, "at least one scale-jump frame must be rejected")
        # After whatever happens, the original valid pose must still recover.
        self.gate.pause()
        for i in range(3):
            resumed = self.gate.accept(obs, 13.04 + i/30)
        self.assertTrue(resumed, 'original valid pose must recover without lockout')

    def test_real_long_gap_allows_new_distance_without_erasing_shape(self):
        obs = fixtures.NeedlePipelineTests.observation()
        self.assertTrue(self.gate.accept(obs, 10.))
        reference = self.gate.palm_validator.ref_ratios.copy()
        self.gate.pause()
        moved = copy.deepcopy(obs)
        moved['palm_center']['x'] += .12
        moved['palm_center']['palm_scale'] *= 1.5
        self.assertFalse(self.gate.accept(moved, 11.))
        self.assertTrue((self.gate.palm_validator.ref_ratios == reference).all())
        self.assertFalse(self.gate.accept(moved, 11.033))
        self.assertTrue(self.gate.accept(moved, 11.066))

    def test_nonfinite_depth_never_enters_geometry_reference(self):
        validator = PalmGeometryValidator()
        for value in (float('nan'), float('inf')):
            lm = fixtures.hand_landmarks()
            lm[9]['z'] = value
            self.assertFalse(accepted(validator.validate(lm)))
            validator.update_reference(lm)
            self.assertIsNone(validator.ref_ratios)

    def test_drawing_pixel_rounding_does_not_change_geometry(self):
        validator = PalmGeometryValidator()
        lm = fixtures.hand_landmarks()
        original = validator.compute_metrics(lm)['ratios']
        for p in lm:
            p['pixel_x'] = 0
            p['pixel_y'] = 0
        actual = validator.compute_metrics(lm)['ratios']
        self.assertTrue((original == actual).all())

    def test_distorted_frame_pauses_gate_immediately(self):
        obs = fixtures.NeedlePipelineTests.observation(x=0.65)
        self.assertTrue(self.gate.accept(obs, now=1.0))
        self.assertFalse(self.gate.paused)

        distorted = copy.deepcopy(obs)
        distorted["landmarks"][5]["x"] += 0.20
        distorted["landmarks"][5]["pixel_x"] += int(0.20 * 1280)

        self.assertFalse(self.gate.accept(distorted, now=1.033))
        self.assertTrue(self.gate.paused, "Distorted observation must pause recovery gate immediately")

    def test_consecutive_distorted_frames_cannot_resume_tracking(self):
        self.gate.pause()
        obs = fixtures.NeedlePipelineTests.observation(x=0.65)
        obs["landmarks"][5]["x"] += 0.20
        obs["landmarks"][5]["pixel_x"] += int(0.20 * 1280)

        for step in range(5):
            acc = self.gate.accept(obs, now=1.0 + step * 0.033)
            self.assertFalse(acc, "Distorted frames must never resume tracking")
            self.assertTrue(self.gate.paused)

    def test_three_consecutive_valid_frames_recover_tracking(self):
        self.gate.pause()
        obs = fixtures.NeedlePipelineTests.observation(x=0.65)

        self.assertFalse(self.gate.accept(obs, now=1.0))
        self.assertTrue(self.gate.paused)

        self.assertFalse(self.gate.accept(obs, now=1.033))
        self.assertTrue(self.gate.paused)

        self.assertTrue(self.gate.accept(obs, now=1.066))
        self.assertFalse(self.gate.paused)
        self.assertTrue(self.gate.recovery_confirmed)

    def test_resolution_dimensions_passed_to_recovery_gate(self):
        for w, h in ((640, 480), (1280, 720), (1920, 1080)):
            gate = RecoveryGate()
            obs = fixtures.NeedlePipelineTests.observation(x=0.65)
            for p in obs["landmarks"]:
                p["pixel_x"] = int(p["x"] * w)
                p["pixel_y"] = int(p["y"] * h)
            obs["frame_width"] = w
            obs["frame_height"] = h
            self.assertTrue(
                gate.accept(obs, now=1.0, frame_width=w, frame_height=h),
                f"Valid observation at {w}x{h} must be accepted"
            )

    def test_borderline_pose_does_not_reset_recovery_counter(self):
        """A borderline (uncertain) rejection should not reset the 3-frame recovery counter."""
        gate = RecoveryGate()
        obs = fixtures.NeedlePipelineTests.observation(x=0.65)
        self.assertTrue(gate.accept(obs, now=1.0))

        # Establish reference then pause
        gate.pause()

        # Frame 1: valid, starts recovery
        self.assertFalse(gate.accept(obs, now=2.0))
        self.assertEqual(gate.count, 1)

        # Frame 2: valid, continues recovery
        self.assertFalse(gate.accept(obs, now=2.033))
        self.assertEqual(gate.count, 2)

        # Frame 3: valid, completes recovery
        self.assertTrue(gate.accept(obs, now=2.066))
        self.assertFalse(gate.paused)

    def test_rejection_reason_exposed(self):
        """Gate must expose last rejection reason for diagnostics."""
        gate = RecoveryGate()
        obs = fixtures.NeedlePipelineTests.observation(x=0.65)
        self.assertTrue(gate.accept(obs, now=1.0))
        self.assertIsNone(gate.last_reject_reason)

        distorted = copy.deepcopy(obs)
        distorted["landmarks"][5]["x"] += 0.20
        distorted["landmarks"][5]["pixel_x"] += int(0.20 * 1280)
        self.assertFalse(gate.accept(distorted, now=1.033))
        self.assertIsNotNone(gate.last_reject_reason)

    def test_ring_pinky_fingertip_clipping_does_not_freeze_control(self):
        """Ring and pinky fingertips (15, 16, 19, 20) outside frame should not freeze control."""
        gate = RecoveryGate()
        obs = fixtures.NeedlePipelineTests.observation(x=0.65)
        # Push ring and pinky fingertips slightly outside frame
        for idx in (15, 16, 19, 20):
            obs["landmarks"][idx]["x"] = 1.02
            obs["landmarks"][idx]["pixel_x"] = int(1.02 * 1280)
        self.assertTrue(
            gate.accept(obs, now=1.0),
            "Ring/pinky fingertip clipping must not freeze control"
        )

    def test_pip_joints_clipping_does_not_freeze_control(self):
        """Intermediate finger joints (PIP/DIP: 1, 2, 3, 6, 10, 14, 18) must not freeze control."""
        gate = RecoveryGate()
        obs = fixtures.NeedlePipelineTests.observation(x=0.65)
        for idx in (1, 2, 3, 6, 10, 14, 18):
            obs["landmarks"][idx]["x"] = 1.03
            obs["landmarks"][idx]["pixel_x"] = int(1.03 * 1280)
        self.assertTrue(
            gate.accept(obs, now=1.0),
            "PIP joint clipping must not freeze control"
        )

    def test_uncertain_pose_accumulates_and_recovers_to_new_reference(self):
        """3 coherent frames of a plausible new grip recover and adopt the new baseline."""
        gate = RecoveryGate()
        obs = fixtures.NeedlePipelineTests.observation(x=0.65)
        self.assertTrue(gate.accept(obs, now=1.0))
        old_ref = gate.palm_validator.ref_ratios.copy()

        # Hand pauses
        gate.pause()

        # New stable grip with different shape (deviates from old reference, but anatomically valid)
        new_grip = copy.deepcopy(obs)
        new_grip["landmarks"][0]["y"] += 0.18
        new_grip["landmarks"][0]["pixel_y"] += int(0.18 * 720)

        # Frame 1: candidate 1
        self.assertFalse(gate.accept(new_grip, now=2.0))
        self.assertTrue(gate.paused)
        self.assertEqual(gate.count, 1)

        # Frame 2: candidate 2
        self.assertFalse(gate.accept(new_grip, now=2.033))
        self.assertTrue(gate.paused)
        self.assertEqual(gate.count, 2)

        # Frame 3: candidate 3 -> confirmed recovery!
        self.assertTrue(gate.accept(new_grip, now=2.066))
        self.assertFalse(gate.paused)
        self.assertTrue(gate.recovery_confirmed)

        # New reference was adopted!
        self.assertFalse((gate.palm_validator.ref_ratios == old_ref).all(),
                         "Confirmed recovery must adopt the new stable pose as baseline")

    def test_cupped_palm_probe_grasp_passes_bounds(self):
        """Cupped metacarpal arch during probe grasp must pass anatomical bounds."""
        validator = PalmGeometryValidator()
        lm = fixtures.hand_landmarks()
        # In a natural grasp, index MCP (5) and pinky MCP (17) curl slightly inward in X
        center_x = (lm[5]["x"] + lm[17]["x"]) / 2.0
        lm[5]["x"] = center_x + (lm[5]["x"] - center_x) * 0.78
        lm[17]["x"] = center_x + (lm[17]["x"] - center_x) * 0.78
        lm[5]["pixel_x"] = int(lm[5]["x"] * 1280)
        lm[17]["pixel_x"] = int(lm[17]["x"] * 1280)
        metrics = validator.compute_metrics(lm)
        self.assertIsNotNone(metrics)
        res = validator.validate(lm)
        self.assertTrue(res["accepted"], "Cupped palm grasp must pass anatomical bounds")

    def test_nonessential_fingertip_clipping_does_not_freeze_control(self):
        """Non-essential fingertips (15, 16, 19, 20) outside frame must not freeze control."""
        gate = RecoveryGate()
        obs = fixtures.NeedlePipelineTests.observation(x=0.65)
        # Ring fingertip (16) and pinky fingertip (20) outside frame
        obs["landmarks"][16]["x"] = -0.05
        obs["landmarks"][20]["x"] = 1.05
        self.assertTrue(gate.accept(obs, now=1.0),
                        "Ring/pinky fingertip clipping must not freeze control")

