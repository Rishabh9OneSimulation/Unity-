import math
from collections import deque
from .needle_gesture_detector import NeedleGestureDetector

class GestureDetector:
    """Recognizes medical hand gestures ('open', 'grab', 'pinch', 'neutral') from 21 MediaPipe 3D landmarks.
    
    Features:
    - Distance-invariant palm scale normalization.
    - Comprehensive needle grip detection (checks thumb contact with index tip, DIP, PIP, and middle joints).
    - Ergonomic ultrasound probe grasp modeling (ring/pinky wrapped, not wide open).
    - Persistent surgical grip hysteresis: Once a tool is gripped (pinch or grab), the tool remains locked
      in the doctor's hand during movement and is ONLY released when the hand is explicitly OPENED.
    - Dropped frames or brief occlusions never erase active grip state.
    """

    def __init__(self, history_len: int = 3):
        self.needle_detector = NeedleGestureDetector()
        self.history_len = history_len
        self.history = {
            "Left": deque(maxlen=history_len),
            "Right": deque(maxlen=history_len),
            "Unknown": deque(maxlen=history_len)
        }
        # Stateful grip latch per hand: preserves active grip across motion jitter & temporary frame drops
        self.active_grip = {
            "Left": "none",
            "Right": "none",
            "Unknown": "none"
        }
        self.probe_release_pending = False

    def cancel_probe_release(self):
        """A tracking interruption cannot confirm a consecutive open-hand release."""
        self.probe_release_pending = False

    @staticmethod
    def _dist_3d(p1: dict, p2: dict) -> float:
        """Calculates Euclidean distance in 3D landmark space."""
        dx = p1["x"] - p2["x"]
        dy = p1["y"] - p2["y"]
        dz = p1.get("z", 0.0) - p2.get("z", 0.0)
        return math.sqrt(dx * dx + dy * dy + dz * dz)

    @staticmethod
    def _dist_2d(p1: dict, p2: dict) -> float:
        """Calculates Euclidean distance in 2D image plane."""
        dx = p1["x"] - p2["x"]
        dy = p1["y"] - p2["y"]
        return math.hypot(dx, dy)

    def detect_gesture(self, landmarks_list: list, hand_label: str = "Unknown",
                       frame_width=1280, frame_height=720, now=None) -> str:
        """Detects whether hand is in 'open', 'grab', 'pinch', or 'neutral' state with grip latching."""
        if hand_label == "Right":
            return self.needle_detector.detect(landmarks_list, frame_width, frame_height, now)

        prev_grip = self.active_grip.get(hand_label, "none")

        if not landmarks_list or len(landmarks_list) < 21:
            if hand_label == "Left":
                self.cancel_probe_release()
            # Maintain active grip even if tracking briefly stutters for a frame
            return prev_grip if prev_grip in ("pinch", "grab") else "neutral"

        wrist = landmarks_list[0]

        # Thumb
        thumb_tip = landmarks_list[4]

        # Index
        index_mcp = landmarks_list[5]
        index_pip = landmarks_list[6]
        index_dip = landmarks_list[7]
        index_tip = landmarks_list[8]

        # Middle
        middle_mcp = landmarks_list[9]
        middle_pip = landmarks_list[10]
        middle_dip = landmarks_list[11]
        middle_tip = landmarks_list[12]

        # Ring
        ring_mcp = landmarks_list[13]
        ring_pip = landmarks_list[14]
        ring_tip = landmarks_list[16]

        # Pinky
        pinky_mcp = landmarks_list[17]
        pinky_pip = landmarks_list[18]
        pinky_tip = landmarks_list[20]

        # 1. Scale Normalization Reference (Palm Scale)
        palm_length = self._dist_3d(wrist, middle_mcp)
        palm_width = self._dist_3d(index_mcp, pinky_mcp)
        palm_scale = max(0.01, (palm_length + palm_width) / 2.0)

        # 2. Curl metrics: Tip to MCP Euclidean distance normalized by palm scale
        curl_idx = self._dist_3d(index_tip, index_mcp) / palm_scale
        curl_mid = self._dist_3d(middle_tip, middle_mcp) / palm_scale
        curl_ring = self._dist_3d(ring_tip, ring_mcp) / palm_scale
        curl_pinky = self._dist_3d(pinky_tip, pinky_mcp) / palm_scale
        avg_tip_dist = (curl_idx + curl_mid + curl_ring + curl_pinky) / 4.0

        # Physiological finger extension detection
        def is_finger_extended(mcp, pip, tip):
            d_wrist_tip = self._dist_3d(wrist, tip)
            d_wrist_pip = self._dist_3d(wrist, pip)
            d_mcp_tip = self._dist_3d(mcp, tip)
            d_mcp_pip = self._dist_3d(mcp, pip)
            return (d_wrist_tip > d_wrist_pip * 1.05) and (d_mcp_tip > d_mcp_pip * 1.10)

        index_ext = is_finger_extended(index_mcp, index_pip, index_tip)
        middle_ext = is_finger_extended(middle_mcp, middle_pip, middle_tip)
        ring_ext = is_finger_extended(ring_mcp, ring_pip, ring_tip)
        pinky_ext = is_finger_extended(pinky_mcp, pinky_pip, pinky_tip)
        num_extended = sum([index_ext, middle_ext, ring_ext, pinky_ext])

        # Anatomical finger curl check (tip curled inward towards palm / wrist)
        def is_curled(mcp, pip, tip, curl_val):
            d_wrist_tip = self._dist_3d(wrist, tip)
            d_wrist_pip = self._dist_3d(wrist, pip)
            return (curl_val < 0.88) or (d_wrist_tip < d_wrist_pip * 1.05 and curl_val < 0.98)

        idx_curled = is_curled(index_mcp, index_pip, index_tip, curl_idx)
        mid_curled = is_curled(middle_mcp, middle_pip, middle_tip, curl_mid)
        ring_curled = is_curled(ring_mcp, ring_pip, ring_tip, curl_ring)
        pinky_curled = is_curled(pinky_mcp, pinky_pip, pinky_tip, curl_pinky)
        curled_outer = sum([mid_curled, ring_curled, pinky_curled])

        # 3. Precision Needle Pinch Measurement (Tip-to-Tip / Pad-to-Pad contact)
        # Direct contact between thumb tip and fingertips (index, middle, ring, or index DIP).
        # NOTE: index_pip knuckle is deliberately excluded so closed fists do NOT register as pinch!
        min_pinch_dist_3d = min(
            self._dist_3d(thumb_tip, index_tip),
            self._dist_3d(thumb_tip, middle_tip),
            self._dist_3d(thumb_tip, ring_tip),
            self._dist_3d(thumb_tip, index_dip)
        ) / palm_scale

        min_pinch_dist_2d = min(
            self._dist_2d(thumb_tip, index_tip),
            self._dist_2d(thumb_tip, middle_tip),
            self._dist_2d(thumb_tip, ring_tip),
            self._dist_2d(thumb_tip, index_dip)
        ) / (palm_scale + 1e-4)

        # 4. Discrete Biomechanical Gesture Classifiers
        # TRUE OPEN HAND (At least 3 fingers extended away from palm, thumb separated)
        is_open_hand = (
            (num_extended >= 3 and min_pinch_dist_3d > 0.48 and avg_tip_dist > 1.15) or
            (num_extended >= 4 and min_pinch_dist_3d > 0.40)
        )

        # PRECISION PINCH CONTACT (Thumb tip touching index, middle, or ring fingertips)
        is_pinch_contact = (min_pinch_dist_3d < 0.38 or min_pinch_dist_2d < 0.26)

        # FIST / POWER GRAB (Fingers curled into palm, and thumb NOT pinching fingertips)
        is_tight_fist = (curled_outer >= 2 and idx_curled and avg_tip_dist < 0.95 and not is_pinch_contact)
        # PROBE GRASP (Ultrasound probe wrapped in palm, outer fingers curled around body)
        is_probe_grasp = (curled_outer >= 2 and avg_tip_dist < 1.05 and num_extended <= 1 and not is_pinch_contact)

        # PINCH HYSTERESIS RETENTION:
        # If doctor was already pinching, keep pinch locked against tracker jitter until fist clenched or hand opened
        maintain_pinch = (
            prev_grip == "pinch" and
            (min_pinch_dist_3d < 0.46 or min_pinch_dist_2d < 0.32) and
            not is_tight_fist and
            not is_open_hand
        )

        # GRAB RETENTION:
        # If doctor was already grabbing, maintain grasp unless explicitly opened or clearly switched to pinch
        maintain_grab = (
            prev_grip == "grab" and
            (is_tight_fist or is_probe_grasp) and
            not is_open_hand and
            not is_pinch_contact
        )

        # 5. Grip State Transition Pipeline
        if hand_label == "Left":
            if is_open_hand and prev_grip in ("pinch", "grab"):
                if not self.probe_release_pending:
                    # One noisy thumb-depth sample can look OPEN even while the
                    # fingers still touch in XY. Confirm on the next observation,
                    # as the needle does, without breaking the current grip.
                    self.probe_release_pending = True
                    return prev_grip
            self.cancel_probe_release()

        if is_open_hand:
            # Doctor opened hand -> release instrument
            raw_gesture = "open"
            self.active_grip[hand_label] = "none"
            if hand_label in self.history:
                self.history[hand_label].clear()
        elif is_pinch_contact or maintain_pinch:
            # Active needle pinch established or held steady during hand motion
            raw_gesture = "pinch"
            self.active_grip[hand_label] = "pinch"
        elif is_tight_fist or is_probe_grasp or maintain_grab:
            # Clenched power fist or ultrasound probe grasp
            raw_gesture = "grab"
            self.active_grip[hand_label] = "grab"
        else:
            # Intermediate / transition state
            if prev_grip in ("pinch", "grab"):
                raw_gesture = prev_grip
            else:
                raw_gesture = "neutral"
                self.active_grip[hand_label] = "none"

        # 6. Temporal smoothing (eliminates single-frame jitter)
        if hand_label not in self.history:
            self.history[hand_label] = deque(maxlen=self.history_len)
        target_hist = self.history[hand_label]
        target_hist.append(raw_gesture)

        counts = {}
        for g in target_hist:
            counts[g] = counts.get(g, 0) + 1

        smoothed_gesture = max(counts, key=counts.get)
        return smoothed_gesture
