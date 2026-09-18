import unittest
import numpy as np
from scipy.spatial.transform import Rotation as R
import sys
import os

# Add tracking root to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from hands.hand_orientation import HandOrientation

class TestWristRotationVerification(unittest.TestCase):
    def setUp(self):
        self.orientation_calc = HandOrientation()
        self.width = 1280
        self.height = 720
        self.aspect_ratio = self.height / self.width  # 0.5625

    def create_synthetic_palm_landmarks(self, wrist_pt, middle_pt, index_pt, pinky_pt):
        """Constructs a minimal 21-landmark list where indices 0, 5, 9, 17 are specified."""
        lms = [{"x": 0.0, "y": 0.0, "z": 0.0} for _ in range(21)]
        lms[0] = {"x": wrist_pt[0], "y": wrist_pt[1], "z": wrist_pt[2]}
        lms[5] = {"x": index_pt[0], "y": index_pt[1], "z": index_pt[2]}
        lms[9] = {"x": middle_pt[0], "y": middle_pt[1], "z": middle_pt[2]}
        lms[17] = {"x": pinky_pt[0], "y": pinky_pt[1], "z": pinky_pt[2]}
        return lms

    def test_landmark_isotropic_scaling_recovers_45_degree_angle(self):
        """Validates that a 45-degree diagonal palm vector measures 45.0 degrees instead of 29.4 degrees."""
        phys_dx = 0.1
        phys_dy = 0.1  # 45-degree direction in physical plane
        norm_dy = phys_dy / self.aspect_ratio

        lms = self.create_synthetic_palm_landmarks(
            wrist_pt=[0.5, 0.5, 0.0],
            middle_pt=[0.5 + phys_dx, 0.5 + norm_dy, 0.0],
            index_pt=[0.55, 0.5, 0.0],
            pinky_pt=[0.45, 0.5, 0.0]
        )

        res = self.orientation_calc.compute_orientation(
            lms, hand_label="Right", frame_width=self.width, frame_height=self.height
        )
        self.assertIsNotNone(res)
        axis_y = np.array(res["axes"]["y"])
        measured_angle = np.degrees(np.arctan2(abs(axis_y[1]), abs(axis_y[0])))
        self.assertAlmostEqual(measured_angle, 45.0, places=2,
            msg=f"Expected isotropic angle ~45 deg, but got {measured_angle:.2f} deg")

    def test_camera_to_world_basis_mapping(self):
        """Validates that R_cam_to_unity = R_x(-90 deg) correctly maps camera axes to Unity world axes."""
        r_x_neg90 = R.from_euler('x', -90, degrees=True)
        rot_mat = r_x_neg90.as_matrix()

        # Vector along camera X (image right):
        v_cam_x = np.array([1.0, 0.0, 0.0])
        v_unity_x = rot_mat @ v_cam_x
        np.testing.assert_allclose(v_unity_x, [1.0, 0.0, 0.0], atol=1e-6)

        # Vector along camera Y (image down):
        v_cam_y = np.array([0.0, 1.0, 0.0])
        v_unity_y = rot_mat @ v_cam_y
        np.testing.assert_allclose(v_unity_y, [0.0, 0.0, -1.0], atol=1e-6)

        # Vector along camera Z (optical axis pointing up):
        v_cam_z = np.array([0.0, 0.0, 1.0])
        v_unity_z = rot_mat @ v_cam_z
        np.testing.assert_allclose(v_unity_z, [0.0, 1.0, 0.0], atol=1e-6)

    def test_wrist_rotation_axes_in_unity_space(self):
        """Validates that physical wrist rotations produce matching Unity world rotation axes."""
        r_x_neg90 = R.from_euler('x', -90, degrees=True)

        # 1. Pitch rotation around world X (+30 deg):
        r_cam_pitch = R.from_euler('x', 30, degrees=True)
        r_unity_pitch = r_x_neg90 * r_cam_pitch * r_x_neg90.inv()
        rotvec_pitch = r_unity_pitch.as_rotvec()
        np.testing.assert_allclose(rotvec_pitch, [np.radians(30), 0.0, 0.0], atol=1e-6)

        # 2. Twist in horizontal table plane (world Y +30 deg):
        r_cam_table_twist = R.from_euler('z', 30, degrees=True)
        r_unity_yaw = r_x_neg90 * r_cam_table_twist * r_x_neg90.inv()
        rotvec_yaw = r_unity_yaw.as_rotvec()
        np.testing.assert_allclose(rotvec_yaw, [0.0, np.radians(30), 0.0], atol=1e-6)

        # 3. Roll along forearm (world Z +30 deg):
        r_cam_forearm_roll = R.from_euler('y', -30, degrees=True)
        r_unity_roll = r_x_neg90 * r_cam_forearm_roll * r_x_neg90.inv()
        rotvec_roll = r_unity_roll.as_rotvec()
        np.testing.assert_allclose(rotvec_roll, [0.0, 0.0, np.radians(30)], atol=1e-6)

if __name__ == "__main__":
    unittest.main()
