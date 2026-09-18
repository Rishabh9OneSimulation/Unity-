import math
import numpy as np

class PalmPose:
    """Calculates stable 3D Palm Center position and isotropic perspective depth (Z) from 21 MediaPipe hand landmarks."""

    def __init__(self, frame_height: int = 720, default_ref_scale: float = 0.108, depth_gain: float = 1.5):
        self.frame_height = frame_height
        self.default_ref_scale = default_ref_scale
        self.depth_gain = depth_gain
        self.ref_scales = {
            "Left": default_ref_scale,
            "Right": default_ref_scale
        }

    def set_reference_scale(self, hand_label: str, scale: float):
        """Sets calibrated resting baseline palm scale for personalized depth normalization."""
        if scale and scale > 0.03:
            self.ref_scales[hand_label] = float(scale)

    def compute_palm_center(self, landmarks_list: list, hand_label: str = "Right",
                            frame_width=None, frame_height=None) -> dict:
        """Computes 3D centroid and isotropic perspective monocular depth from rigid palm skeletal geometry.
        
        Isotropic Pixel-Space Scale:
        - Uses true pixel-space distances to eliminate 16:9 aspect ratio distortion between vertical and horizontal hand grips.
        - Measures the 3D norms across the rigid metacarpal arch (Wrist <-> Middle MCP and Index MCP <-> Pinky MCP).
        - Invariant to wrist pitch and yaw tilts.
        - Z = 0.0 at baseline resting distance.
        - Z > 0.0 when moving forward (closer to camera / into patient phantom).
        - Z < 0.0 when pulling backward (further from camera / away from phantom).
        """
        if not landmarks_list or len(landmarks_list) < 21:
            return None

        # Structural rigid palm landmarks
        w_lm = landmarks_list[0]   # Wrist
        i_lm = landmarks_list[5]   # Index MCP
        m_lm = landmarks_list[9]   # Middle MCP
        p_lm = landmarks_list[17]  # Pinky MCP

        palm_x = (w_lm["x"] + i_lm["x"] + p_lm["x"]) / 3.0
        palm_y = (w_lm["y"] + i_lm["y"] + p_lm["y"]) / 3.0

        pixel_x = int((w_lm["pixel_x"] + i_lm["pixel_x"] + p_lm["pixel_x"]) / 3.0)
        pixel_y = int((w_lm["pixel_y"] + i_lm["pixel_y"] + p_lm["pixel_y"]) / 3.0)

        # Approximate frame dimensions from landmarks if available
        f_h = frame_height if frame_height and frame_height > 0 else self.frame_height
        if frame_height is None and w_lm.get("pixel_y") and w_lm.get("y") and w_lm["y"] > 0.01:
            f_h = max(360, int(round(w_lm["pixel_y"] / w_lm["y"])))

        # Isotropic pixel-space skeletal dimensions:
        # Longitudinal length (Wrist -> Middle MCP)
        dl_x = float(w_lm["pixel_x"] - m_lm["pixel_x"])
        dl_y = float(w_lm["pixel_y"] - m_lm["pixel_y"])
        # MediaPipe z is scaled proportionally to frame width in pixel units
        f_w = frame_width if frame_width and frame_width > 0 else int(round(f_h * (16.0 / 9.0)))
        dl_z = float(w_lm.get("z", 0.0) - m_lm.get("z", 0.0)) * f_w
        span_longitudinal = math.sqrt(dl_x * dl_x + dl_y * dl_y + dl_z * dl_z)

        # Transverse width (Index MCP -> Pinky MCP)
        dw_x = float(i_lm["pixel_x"] - p_lm["pixel_x"])
        dw_y = float(i_lm["pixel_y"] - p_lm["pixel_y"])
        dw_z = float(i_lm.get("z", 0.0) - p_lm.get("z", 0.0)) * f_w
        span_transverse = math.sqrt(dw_x * dw_x + dw_y * dw_y + dw_z * dw_z)

        # Average rigid palm skeletal span normalized by frame height
        apparent_scale = ((span_longitudinal + span_transverse) / 2.0) / f_h

        # Monocular perspective depth calculation relative to baseline reference
        ref_scale = self.ref_scales.get(hand_label, self.default_ref_scale)
        if ref_scale <= 0.01:
            ref_scale = self.default_ref_scale

        # Relative expansion ratio:
        # Forward (closer to camera): apparent > ref -> positive depth Z
        # Backward (away from camera): apparent < ref -> negative depth Z
        relative_diff = (apparent_scale - ref_scale) / ref_scale
        palm_z = max(-0.8, min(0.8, relative_diff * self.depth_gain))

        return {
            "x": palm_x,
            "y": palm_y,
            "z": palm_z,
            "pixel_x": pixel_x,
            "pixel_y": pixel_y,
            "palm_scale": apparent_scale
        }
