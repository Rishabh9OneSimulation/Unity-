import math
import numpy as np


class PalmGeometryValidator:
    """Validates palm skeletal geometry, orientation conditioning, and motion consistency.
    
    Protects against MediaPipe misidentifications where background objects or shadows
    distort knuckles (0, 5, 9, 13, 17) and drag the centroid, without introducing
    latency or blocking genuine fast hand movements.
    
    Validation returns a structured result distinguishing:
    - *definite reject*: anatomically impossible poses (collapsed, degenerate, NaN).
    - *uncertain reject*: borderline historical deviation that should not reset recovery.
    """

    # Key metacarpal landmarks
    WRIST = 0
    INDEX_MCP = 5
    MIDDLE_MCP = 9
    RING_MCP = 13
    PINKY_MCP = 17

    # Result helpers
    @staticmethod
    def _accept():
        return {"accepted": True, "definite": False, "reason": None}

    @staticmethod
    def _reject(reason, definite=True):
        return {"accepted": False, "definite": definite, "reason": reason}

    def __init__(self, history_decay: float = 0.08, max_shape_dev: float = 0.50,
                 min_orthogonality: float = 0.20):
        self.history_decay = history_decay
        self.max_shape_dev = max_shape_dev
        self.min_orthogonality = min_orthogonality

        self.ref_ratios = None
        self.prev_pos = None
        self.prev_scale = None
        self.prev_geometry_scale = None
        self.last_accept_time = None
        self.last_observation_time = None

    def reset_motion(self):
        """Resets short-term velocity and motion prediction state without clearing trusted hand geometry."""
        self.prev_pos = None
        self.prev_scale = None
        self.prev_geometry_scale = None
        self.last_accept_time = None

    def reset_geometry(self):
        """Explicitly clears trusted geometry reference (e.g. on full re-calibration or session reset)."""
        self.ref_ratios = None
        self.reset_motion()
        self.last_observation_time = None

    def reset_history(self):
        """Backwards-compatible full reset."""
        self.reset_geometry()

    @staticmethod
    def _to_isotropic_points(landmarks, frame_width=1280, frame_height=720):
        """Extracts 3D isotropic pixel coordinates for palm landmarks."""
        f_w = float(frame_width) if frame_width and frame_width > 0 else 1280.0
        f_h = float(frame_height) if frame_height and frame_height > 0 else 720.0

        pts = {}
        for idx in (0, 5, 9, 13, 17):
            lm = landmarks[idx]
            px = float(lm["x"]) * f_w
            py = float(lm["y"]) * f_h
            pz = float(lm.get("z", 0.0)) * f_w
            pts[idx] = np.array([px, py, pz], dtype=float)
        return pts

    def compute_metrics(self, landmarks, frame_width=1280, frame_height=720):
        """Computes scale-normalized palm geometric ratios and orientation orthogonality."""
        if not landmarks or len(landmarks) < 21:
            return None

        # Check finiteness of palm landmarks
        for idx in (0, 5, 9, 13, 17):
            lm = landmarks[idx]
            if not all(math.isfinite(lm.get(k, float("nan"))) for k in ("x", "y", "z")):
                return None

        pts = self._to_isotropic_points(landmarks, frame_width, frame_height)
        if not all(np.all(np.isfinite(p)) for p in pts.values()):
            return None
        p0 = pts[0]
        p5 = pts[5]
        p9 = pts[9]
        p13 = pts[13]
        p17 = pts[17]

        # Longitudinal vector (Wrist -> Middle MCP)
        v_long = p9 - p0
        l_palm = float(np.linalg.norm(v_long))
        if l_palm < 1e-4:
            return None

        # Transverse vector (Pinky MCP -> Index MCP)
        v_trans = p5 - p17
        w_knuckles = float(np.linalg.norm(v_trans))
        if w_knuckles < 1e-4:
            return None

        # 1. Metacarpal aspect ratio: Transverse span vs Longitudinal length
        aspect_ratio = w_knuckles / l_palm

        # 2. Adjacent knuckle segment spans relative to total knuckle width W
        d_5_9 = float(np.linalg.norm(p5 - p9))
        d_9_13 = float(np.linalg.norm(p9 - p13))
        d_13_17 = float(np.linalg.norm(p13 - p17))

        r_5_9 = d_5_9 / w_knuckles
        r_9_13 = d_9_13 / w_knuckles
        r_13_17 = d_13_17 / w_knuckles

        # Sum of segments across knuckle arch relative to chord span
        arch_ratio = (d_5_9 + d_9_13 + d_13_17) / w_knuckles

        # 3. Radial knuckle distances from wrist relative to longitudinal length L
        r_0_5 = float(np.linalg.norm(p5 - p0)) / l_palm
        r_0_13 = float(np.linalg.norm(p13 - p0)) / l_palm
        r_0_17 = float(np.linalg.norm(p17 - p0)) / l_palm

        # 4. Orientation conditioning / orthogonality between knuckle line and wrist axis
        cross_norm = float(np.linalg.norm(np.cross(v_trans, v_long)))
        sin_angle = cross_norm / (w_knuckles * l_palm)

        ratios = np.array([aspect_ratio, r_0_5, r_0_13, r_0_17, r_5_9, r_9_13, r_13_17], dtype=float)

        return {
            "l_palm": l_palm,
            "w_knuckles": w_knuckles,
            "aspect_ratio": aspect_ratio,
            "arch_ratio": arch_ratio,
            "ratios": ratios,
            "sin_angle": sin_angle,
            "r_5_9": r_5_9,
            "r_9_13": r_9_13,
            "r_13_17": r_13_17,
            "r_0_5": r_0_5,
            "r_0_13": r_0_13,
            "r_0_17": r_0_17,
        }

    def validate(self, landmarks, palm_center=None, now=None,
                 frame_width=1280, frame_height=720) -> dict:
        """Validates palm shape, orientation conditioning, and motion consistency.
        
        Returns dict with keys:
          accepted: bool - whether the observation should be used.
          definite: bool - True if the rejection is structurally certain (collapsed, NaN, etc.).
                           False if the rejection is a borderline historical deviation.
          reason:   str|None - machine-readable rejection reason for diagnostics.
        """
        # Expire motion only after an actual gap in observations, not because
        # continuously arriving bad observations have been rejected for a while.
        if now is not None:
            if self.last_observation_time is not None and now - self.last_observation_time > .5:
                self.reset_motion()
            self.last_observation_time = now

        f_h = float(frame_height) if frame_height and frame_height > 0 else 720.0

        metrics = self.compute_metrics(landmarks, frame_width, frame_height)
        if metrics is None:
            return self._reject("invalid_metrics")

        # A. Anatomical Sanity Bounds — these are DEFINITE rejects.
        # Structurally impossible poses (collapsed, inverted, or degenerate).
        if not (0.30 <= metrics["aspect_ratio"] <= 1.70):
            return self._reject("aspect_ratio")

        if not (0.06 <= metrics["r_5_9"] <= 0.80):
            return self._reject("knuckle_5_9")
        if not (0.06 <= metrics["r_9_13"] <= 0.75):
            return self._reject("knuckle_9_13")
        if not (0.06 <= metrics["r_13_17"] <= 0.80):
            return self._reject("knuckle_13_17")

        if not (0.85 <= metrics["arch_ratio"] <= 1.85):
            return self._reject("arch_ratio")

        if not (0.40 <= metrics["r_0_5"] <= 1.70):
            return self._reject("radial_0_5")
        if not (0.40 <= metrics["r_0_13"] <= 1.70):
            return self._reject("radial_0_13")
        if not (0.40 <= metrics["r_0_17"] <= 1.70):
            return self._reject("radial_0_17")

        if metrics["sin_angle"] < self.min_orthogonality:
            return self._reject("degenerate_orientation")

        # B. Historical Consistency Check — UNCERTAIN reject (borderline, not structural).
        # Uses the SAME limit for all paths. No separate stricter "recovery" threshold.
        current_ratios = metrics["ratios"]
        if self.ref_ratios is not None:
            rel_diffs = np.abs(current_ratios - self.ref_ratios) / np.maximum(self.ref_ratios, 1e-4)
            max_dev = float(np.max(rel_diffs))
            if max_dev > self.max_shape_dev:
                return self._reject("shape_deviation", definite=False)

        # C. Combined Motion Consistency Check — UNCERTAIN reject.
        if palm_center is not None and self.prev_pos is not None and now is not None and self.last_accept_time is not None:
            dt = max(0.0, now - self.last_accept_time)
            curr_pos = [palm_center.get(k, 0.0) for k in ("x", "y", "z")]
            curr_scale = palm_center.get("palm_scale")

            # Scale-supported depth change detection
            scale_supported = False
            if curr_scale and self.prev_scale and self.prev_geometry_scale:
                geometry_scale = (metrics['l_palm'] + metrics['w_knuckles']) / (2. * f_h)
                measured_ratio = geometry_scale / self.prev_geometry_scale
                reported_ratio = curr_scale / self.prev_scale
                shape_error = (float(np.max(np.abs(current_ratios - self.ref_ratios) /
                               np.maximum(self.ref_ratios, 1e-4))) if self.ref_ratios is not None else 0.)
                scale_supported = (shape_error <= .15 and measured_ratio > 0 and
                                   abs(reported_ratio / measured_ratio - 1.) <= .10)

            if dt <= 0.15:
                pos_disp = math.dist(curr_pos, self.prev_pos)
                if pos_disp > 0.08:
                    if curr_scale and self.prev_scale and self.prev_scale > 0.01:
                        scale_ratio = curr_scale / self.prev_scale
                        if abs(scale_ratio - 1.0) > 0.35 and not scale_supported:
                            return self._reject("scale_jump", definite=False)

                    if self.ref_ratios is not None:
                        rel_diffs = np.abs(current_ratios - self.ref_ratios) / np.maximum(self.ref_ratios, 1e-4)
                        if float(np.max(rel_diffs)) > (self.max_shape_dev * 0.70):
                            return self._reject("shape_jump", definite=False)
            elif dt <= 1.0:
                # Scale jump across gap
                if curr_scale and self.prev_scale and self.prev_scale > 0.01:
                    scale_ratio = curr_scale / self.prev_scale
                    if abs(scale_ratio - 1.0) > 0.35 and not scale_supported:
                        return self._reject("reacq_scale_jump", definite=False)

        return self._accept()

    def force_reference(self, landmarks, palm_center=None, now=None,
                        frame_width=1280, frame_height=720):
        """Directly sets baseline reference to a confirmed stable recovery pose without historical blending."""
        f_h = float(frame_height) if frame_height and frame_height > 0 else 720.0
        metrics = self.compute_metrics(landmarks, frame_width, frame_height)
        if metrics is None:
            return

        self.ref_ratios = metrics["ratios"].copy()
        if palm_center is not None:
            self.prev_pos = [palm_center.get(k, 0.0) for k in ("x", "y", "z")]
            self.prev_scale = palm_center.get("palm_scale")
            self.prev_geometry_scale = (metrics['l_palm'] + metrics['w_knuckles']) / (2. * f_h)
        if now is not None:
            self.last_accept_time = now
            self.last_observation_time = now

    def update_reference(self, landmarks, palm_center=None, now=None,
                         frame_width=1280, frame_height=720):
        """Updates trusted baseline references with an accepted observation."""
        f_h = float(frame_height) if frame_height and frame_height > 0 else 720.0
        metrics = self.compute_metrics(landmarks, frame_width, frame_height)
        if metrics is None:
            return

        current_ratios = metrics["ratios"]
        if self.ref_ratios is None:
            self.ref_ratios = current_ratios.copy()
        else:
            self.ref_ratios = (1.0 - self.history_decay) * self.ref_ratios + self.history_decay * current_ratios

        if palm_center is not None:
            self.prev_pos = [palm_center.get(k, 0.0) for k in ("x", "y", "z")]
            self.prev_scale = palm_center.get("palm_scale")
            self.prev_geometry_scale = (metrics['l_palm'] + metrics['w_knuckles']) / (2. * f_h)
        if now is not None:
            self.last_accept_time = now
            self.last_observation_time = now
