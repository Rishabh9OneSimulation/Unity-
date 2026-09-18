import time
import math

class ReadyPoseCalibration:
    """Capture a comfortable, visible resting pose; no metric camera distance is assumed."""

    def __init__(self, target_distance_cm: float = 45.0, tolerance_cm: float = 15.0, stability_sec: float = 0.4,
                 min_separation_ratio: float = 0.08, max_separation_ratio: float = 0.90):
        # Legacy constructor arguments retained for callers; uncalibrated pixels
        # cannot enforce a physical distance in centimetres.
        self.target_distance_cm = target_distance_cm
        self.tolerance_cm = tolerance_cm
        self.stability_sec = stability_sec
        self.stable_since = None
        self.is_calibrated = False
        self.calibrated_scales = {"Left": None, "Right": None}
        self.min_separation_ratio = min_separation_ratio
        self.max_separation_ratio = max_separation_ratio
        self.candidate_pose = None

    def _restart_acquisition(self):
        self.stable_since = None
        self.candidate_pose = None

    def get_calibrated_scale(self, hand_label: str):
        """Returns personalized resting palm scale captured during ready-pose calibration."""
        return self.calibrated_scales.get(hand_label)

    def process(self, hands_data: dict) -> bool:
        """Latch depth reference once both visible palms remain steady at the chosen distance."""
        # Keep the resting depth reference fixed after acquisition. Updating it as
        # the hands move would continually recenter the camera-depth measurement.
        if self.is_calibrated:
            return True

        current_time = time.time()
        left_hand = hands_data.get("Left")
        right_hand = hands_data.get("Right")

        if not left_hand or not right_hand or left_hand.get("held") or right_hand.get("held"):
            self._restart_acquisition()
            return self.is_calibrated

        left_palm = left_hand.get("palm_center")
        right_palm = right_hand.get("palm_center")

        if not left_palm or not right_palm:
            self._restart_acquisition()
            return self.is_calibrated

        width = hands_data.get("frame_width", 1280)
        height = hands_data.get("frame_height", 720)
        if width <= 0 or height <= 0:
            self._restart_acquisition()
            return False
        palms = (left_palm, right_palm)
        if any(not all(math.isfinite(p.get(k, float("nan"))) for k in
                       ("pixel_x", "pixel_y", "palm_scale")) or p["palm_scale"] <= 0.03
               for p in palms):
            self._restart_acquisition()
            return False
        # At a closer distance, hand separation occupies more of the image. Use
        # image-relative limits instead of requiring a particular pixel spacing.
        # Refuse a clipped resting hand rather than learning its partial geometry.
        for hand in (left_hand, right_hand):
            landmarks = hand.get("landmarks")
            if landmarks and (len(landmarks) < 21 or any(
                    not (0.01 <= p["x"] <= 0.99 and 0.01 <= p["y"] <= 0.99)
                    for p in landmarks)):
                self._restart_acquisition()
                return False

        dist_px = math.hypot(left_palm["pixel_x"] - right_palm["pixel_x"], left_palm["pixel_y"] - right_palm["pixel_y"])
        separation_ratio = dist_px / width
        if self.min_separation_ratio <= separation_ratio <= self.max_separation_ratio:
            pose = [(p["pixel_x"] / width, p["pixel_y"] / height, p["palm_scale"]) for p in palms]
            if self.candidate_pose is not None and any(
                    math.hypot(p[0] - c[0], p[1] - c[1]) > 0.025 or
                    abs(p[2] / c[2] - 1.0) > 0.08
                    for p, c in zip(pose, self.candidate_pose)):
                self._restart_acquisition()
            if self.stable_since is None:
                self.stable_since = current_time
                self.candidate_pose = pose
            elif (current_time - self.stable_since) >= self.stability_sec:
                self.is_calibrated = True
                # Latch shared baseline resting palm scale for depth normalization
                scales = []
                if left_palm and left_palm.get("palm_scale"):
                    scales.append(left_palm["palm_scale"])
                if right_palm and right_palm.get("palm_scale"):
                    scales.append(right_palm["palm_scale"])
                if scales:
                    shared_scale = sum(scales) / len(scales)
                    self.calibrated_scales["Left"] = shared_scale
                    self.calibrated_scales["Right"] = shared_scale
        else:
            self._restart_acquisition()

        return self.is_calibrated
