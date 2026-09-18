import unittest
from unittest.mock import patch

from calibration.ready_pose_calibration import ReadyPoseCalibration
from hands.palm_pose import PalmPose


class ReadyPoseCalibrationTests(unittest.TestCase):
    def setUp(self):
        self.calibration = ReadyPoseCalibration(stability_sec=0.4)
        self.clock = patch(
            "calibration.ready_pose_calibration.time.time", return_value=10.0
        )
        self.now = self.clock.start()
        self.addCleanup(self.clock.stop)

    @staticmethod
    def hands(left_scale=0.108, right_scale=0.108):
        return {
            "Left": {
                "palm_center": {
                    "pixel_x": 100,
                    "pixel_y": 200,
                    "palm_scale": left_scale,
                }
            },
            "Right": {
                "palm_center": {
                    "pixel_x": 500,
                    "pixel_y": 200,
                    "palm_scale": right_scale,
                }
            },
        }

    def acquire(self):
        self.assertFalse(self.calibration.process(self.hands()))
        self.now.return_value = 10.5
        self.assertTrue(self.calibration.process(self.hands()))

    def test_waits_for_stability_before_capturing_reference(self):
        self.assertFalse(self.calibration.process(self.hands(0.10, 0.12)))
        self.now.return_value = 10.2
        self.assertFalse(self.calibration.process(self.hands(0.10, 0.12)))
        self.assertIsNone(self.calibration.get_calibrated_scale("Left"))
        self.assertIsNone(self.calibration.get_calibrated_scale("Right"))

        self.now.return_value = 10.5
        self.assertTrue(self.calibration.process(self.hands(0.10, 0.12)))
        self.assertAlmostEqual(self.calibration.get_calibrated_scale("Left"), 0.11)
        self.assertAlmostEqual(self.calibration.get_calibrated_scale("Right"), 0.11)

    def test_reference_stays_fixed_when_both_hands_change_height(self):
        self.acquire()

        for timestamp, scale in [(11.0, 0.081), (11.5, 0.14), (12.0, 0.081)]:
            self.now.return_value = timestamp
            self.assertTrue(self.calibration.process(self.hands(scale, scale)))
            self.assertAlmostEqual(self.calibration.get_calibrated_scale("Left"), 0.108)
            self.assertAlmostEqual(self.calibration.get_calibrated_scale("Right"), 0.108)

    def test_tracking_loss_and_reacquisition_keep_reference(self):
        self.acquire()
        self.now.return_value = 20.0
        self.assertTrue(self.calibration.process({}))

        held_hands = self.hands(0.07, 0.08)
        held_hands["Left"]["held"] = True
        self.assertTrue(self.calibration.process(held_hands))
        self.assertTrue(self.calibration.process(self.hands(0.07, 0.08)))
        self.assertAlmostEqual(self.calibration.get_calibrated_scale("Left"), 0.108)
        self.assertAlmostEqual(self.calibration.get_calibrated_scale("Right"), 0.108)

    def test_missing_hand_restarts_initial_stability_window(self):
        self.assertFalse(self.calibration.process(self.hands()))
        self.now.return_value = 10.3
        self.assertFalse(self.calibration.process({"Left": self.hands()["Left"]}))
        self.now.return_value = 10.5
        self.assertFalse(self.calibration.process(self.hands()))
        self.now.return_value = 10.7
        self.assertFalse(self.calibration.process(self.hands()))
        self.now.return_value = 11.0
        self.assertTrue(self.calibration.process(self.hands()))

    def test_held_hands_cannot_trigger_initial_calibration(self):
        held_hands = self.hands()
        held_hands["Left"]["held"] = True
        self.assertFalse(self.calibration.process(held_hands))
        self.now.return_value = 20.0
        self.assertFalse(self.calibration.process(held_hands))
        self.assertFalse(self.calibration.is_calibrated)

    def test_closer_resting_distance_and_wide_spacing_are_accepted(self):
        hands = self.hands(0.18, 0.18)
        hands["Left"]["palm_center"]["pixel_x"] = 130
        hands["Right"]["palm_center"]["pixel_x"] = 1150
        self.assertFalse(self.calibration.process(hands))
        self.now.return_value = 10.5
        self.assertTrue(self.calibration.process(hands))
        self.assertAlmostEqual(self.calibration.get_calibrated_scale("Left"), .18)

    def test_comfortable_narrow_spacing_is_accepted(self):
        hands = self.hands(.18, .18)
        hands["Left"]["palm_center"]["pixel_x"] = 550
        hands["Right"]["palm_center"]["pixel_x"] = 730
        self.calibration.process(hands)
        self.now.return_value = 10.5
        self.assertTrue(self.calibration.process(hands))

    def test_spacing_is_resolution_independent(self):
        for width, height in ((640, 480), (1280, 720), (1920, 1080)):
            calibration = ReadyPoseCalibration()
            hands = self.hands(.18, .18)
            hands.update(frame_width=width, frame_height=height)
            for key, x in (("Left", .15), ("Right", .85)):
                hands[key]["palm_center"].update(pixel_x=x * width, pixel_y=.5 * height)
            self.now.return_value = 20
            calibration.process(hands)
            self.now.return_value = 20.5
            self.assertTrue(calibration.process(hands))

    def test_moving_toward_camera_restarts_stability_window(self):
        self.calibration.process(self.hands(.11, .11))
        self.now.return_value = 10.5
        self.assertFalse(self.calibration.process(self.hands(.18, .18)))
        self.now.return_value = 11
        self.assertTrue(self.calibration.process(self.hands(.18, .18)))

    def test_clipped_or_invalid_hands_cannot_establish_reference(self):
        hands = self.hands(.18, .18)
        hands["Right"]["landmarks"] = [{"x": .5, "y": .5} for _ in range(21)]
        hands["Right"]["landmarks"][8]["x"] = 1.05
        self.calibration.process(hands)
        self.now.return_value = 11
        self.assertFalse(self.calibration.process(hands))
        hands = self.hands(float("nan"), .18)
        self.assertFalse(self.calibration.process(hands))

    def test_close_reference_recenters_depth_and_keeps_original_motion_range(self):
        width, height = 1280, 720

        def landmarks(size):
            points = [{"x": .5, "y": .5, "z": 0., "pixel_x": 640, "pixel_y": 360}
                      for _ in range(21)]
            for index, dx, dy in ((0, 0, size / 2), (9, 0, -size / 2),
                                  (5, -size / 2, 0), (17, size / 2, 0)):
                points[index].update(pixel_x=640 + dx, pixel_y=360 + dy,
                                     x=(640 + dx) / width, y=(360 + dy) / height)
            return points

        for label in ("Left", "Right"):
            calculator = PalmPose()
            # A larger image of the palm represents a closer resting hand.
            close = calculator.compute_palm_center(landmarks(144), label, width, height)
            calculator.set_reference_scale(label, close["palm_scale"])
            neutral = calculator.compute_palm_center(landmarks(144), label, width, height)
            farther = calculator.compute_palm_center(landmarks(120), label, width, height)
            nearer = calculator.compute_palm_center(landmarks(168), label, width, height)
            self.assertAlmostEqual(neutral["z"], 0.)
            self.assertAlmostEqual(farther["z"], -.25)
            self.assertAlmostEqual(nearer["z"], .25)
            self.assertEqual(calculator.compute_palm_center(landmarks(300), label, width, height)["z"], .8)
            self.assertEqual(calculator.compute_palm_center(landmarks(40), label, width, height)["z"], -.8)

    def test_palm_depth_uses_actual_frame_width_instead_of_assuming_16_by_9(self):
        points = [{"x": .5, "y": .5, "z": 0., "pixel_x": 320, "pixel_y": 240}
                  for _ in range(21)]
        points[9]["z"] = .1
        points[5]["z"] = .05
        points[17]["z"] = -.05
        pose = PalmPose().compute_palm_center(points, "Right", 640, 480)
        self.assertAlmostEqual(pose["palm_scale"], 64 / 480)


if __name__ == "__main__":
    unittest.main()
