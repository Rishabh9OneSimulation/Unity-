import numpy as np
from scipy.spatial.transform import Rotation as R

class HandOrientation:
    """Calculates 3D orientation vector, rotation matrix, Euler angles, and 6DoF Quaternion for hand pose."""

    def __init__(self):
        pass

    def compute_orientation(self, landmarks_list: list, hand_label: str = "Right", frame_width: int = 1280, frame_height: int = 720) -> dict:
        """Calculates 3D coordinate frame (X, Y, Z axes), Euler angles, and Quaternion (qx, qy, qz, qw)."""
        if not landmarks_list or len(landmarks_list) < 21:
            return None

        # Isotropic landmark scaling: MediaPipe X/Z use image-width units while Y uses image-height units.
        # Scale Y by (frame_height / frame_width) to measure palm vectors in common isotropic units.
        scale_y = float(frame_height) / float(frame_width) if frame_width > 0 else 1.0

        # Convert landmarks to 3D numpy arrays in common isotropic units
        wrist = np.array([landmarks_list[0]["x"], landmarks_list[0]["y"] * scale_y, landmarks_list[0]["z"]])
        index_mcp = np.array([landmarks_list[5]["x"], landmarks_list[5]["y"] * scale_y, landmarks_list[5]["z"]])
        middle_mcp = np.array([landmarks_list[9]["x"], landmarks_list[9]["y"] * scale_y, landmarks_list[9]["z"]])
        pinky_mcp = np.array([landmarks_list[17]["x"], landmarks_list[17]["y"] * scale_y, landmarks_list[17]["z"]])

        # 1. Y Axis (Hand Longitudinal Direction: Wrist -> Middle MCP)
        vec_y = middle_mcp - wrist
        norm_y = np.linalg.norm(vec_y)
        if norm_y < 1e-6:
            return None
        axis_y = vec_y / norm_y

        # 2. X Raw (Transverse Direction: Pinky MCP -> Index MCP)
        vec_x_raw = index_mcp - pinky_mcp
        if hand_label == "Left":
            vec_x_raw = pinky_mcp - index_mcp  # Maintain consistent coordinate frame orientation
        norm_x_raw = np.linalg.norm(vec_x_raw)
        if norm_x_raw < 1e-6:
            return None

        # 3. Z Axis (Palm Normal Direction: X x Y)
        axis_z = np.cross(vec_x_raw, axis_y)
        norm_z = np.linalg.norm(axis_z)
        if norm_z < 1e-6:
            return None
        sin_angle = float(min(1.0, max(0.0, norm_z / norm_x_raw)))
        axis_z = axis_z / norm_z

        # 4. Re-orthonormalize X Axis (Z x Y)
        axis_x = np.cross(axis_y, axis_z)
        axis_x = axis_x / np.linalg.norm(axis_x)

        # 3x3 Rotation Matrix: columns are local X, Y, Z axes
        rot_matrix = np.column_stack((axis_x, axis_y, axis_z))

        # Convert to Quaternion (qx, qy, qz, qw) using SciPy
        rot = R.from_matrix(rot_matrix)
        quat = rot.as_quat()  # Returns [qx, qy, qz, qw]
        euler_deg = rot.as_euler('xyz', degrees=True)  # [Roll, Pitch, Yaw]

        return {
            "matrix": rot_matrix,
            "conditioning": sin_angle,
            "is_well_conditioned": bool(sin_angle >= 0.28),
            "quaternion": {
                "x": float(quat[0]),
                "y": float(quat[1]),
                "z": float(quat[2]),
                "w": float(quat[3])
            },
            "euler_deg": {
                "roll": float(euler_deg[0]),
                "pitch": float(euler_deg[1]),
                "yaw": float(euler_deg[2])
            },
            "axes": {
                "x": axis_x.tolist(),
                "y": axis_y.tolist(),
                "z": axis_z.tolist()
            }
        }
