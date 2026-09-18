import time
import math

class LandmarkProcessor:
    """Extracts, structures, and stabilizes normalized 3D landmarks with independent hand resolution and zero-dropout temporal persistence."""

    def __init__(self, max_hold_seconds: float = 0.70):
        self.max_hold_seconds = max_hold_seconds
        # Memory stores: { "Left": {"landmarks": [...], "confidence": float, "last_seen": timestamp}, "Right": ... }
        self.history = {}

    def extract_landmarks(self, results, frame_width: int, frame_height: int) -> dict:
        """Parses MediaPipe results into structured 3D landmark data per hand with independent Left/Right resolution."""
        current_time = time.time()
        detected_list = []

        if results is not None and results.multi_hand_landmarks and results.multi_handedness:
            for hand_landmarks, handedness in zip(results.multi_hand_landmarks, results.multi_handedness):
                raw_label = handedness.classification[0].label
                confidence = handedness.classification[0].score

                landmarks_list = []
                sum_x = 0.0
                for lm in hand_landmarks.landmark:
                    sum_x += lm.x
                    landmarks_list.append({
                        "x": lm.x,
                        "y": lm.y,
                        "z": lm.z,
                        "pixel_x": int(lm.x * frame_width),
                        "pixel_y": int(lm.y * frame_height)
                    })

                avg_x = sum_x / len(hand_landmarks.landmark)
                # Default safe label fallback (mirrored camera inverts raw MediaPipe label)
                default_lbl = "Left" if raw_label == "Right" else "Right"
                detected_list.append({
                    "label": default_lbl,
                    "raw_label": raw_label,
                    "confidence": float(confidence),
                    "avg_x": avg_x,
                    "landmarks": landmarks_list
                })

        # Keep top 2 highest confidence hands if MediaPipe returns spurious detections (>2)
        if len(detected_list) > 2:
            detected_list.sort(key=lambda item: item["confidence"], reverse=True)
            detected_list = detected_list[:2]

        # Independent Left / Right Hand Assignment
        if len(detected_list) >= 2:
            # When two hands are present: left-most is Left (Probe), right-most is Right (Needle)
            detected_list.sort(key=lambda item: item["avg_x"])
            detected_list[0]["label"] = "Left"
            detected_list[1]["label"] = "Right"
        elif len(detected_list) == 1:
            hand_item = detected_list[0]
            avg_x = hand_item["avg_x"]

            # Independent single-hand resolution:
            left_hist = self.history.get("Left")
            right_hist = self.history.get("Right")

            left_active = left_hist and (current_time - left_hist.get("last_seen", 0) < 1.2)
            right_active = right_hist and (current_time - right_hist.get("last_seen", 0) < 1.2)

            if left_active and not right_active:
                # Left hand was recently tracked; unless hand is clearly deep in the right workspace, keep as Left
                hand_item["label"] = "Left" if avg_x < 0.62 else "Right"
            elif right_active and not left_active:
                # Right hand was recently tracked; unless hand is clearly deep in the left workspace, keep as Right
                hand_item["label"] = "Right" if avg_x > 0.38 else "Left"
            elif left_active and right_active:
                # Both were active recently: assign to whichever hand's previous position is closer
                wrist_x = hand_item["landmarks"][0]["x"]
                left_wrist_x = left_hist["landmarks"][0]["x"]
                right_wrist_x = right_hist["landmarks"][0]["x"]
                if abs(wrist_x - left_wrist_x) < abs(wrist_x - right_wrist_x):
                    hand_item["label"] = "Left"
                else:
                    hand_item["label"] = "Right"
            else:
                # Cold start (no recent history): Screen workspace partitioning
                # In mirrored camera view, Left workspace is x < 0.50, Right workspace is x >= 0.50
                hand_item["label"] = "Left" if avg_x < 0.50 else "Right"

        # Update history with freshly detected hands
        newly_detected_keys = set()
        for item in detected_list:
            lbl = item["label"]
            newly_detected_keys.add(lbl)
            self.history[lbl] = {
                "tracked": True,
                "confidence": item["confidence"],
                "landmarks": item["landmarks"],
                "last_seen": current_time,
                "held": False
            }

        # Purge opposite label from history only if it collides spatially (<100px) with a newly detected active hand
        for active_key in newly_detected_keys:
            active_wrist = self.history[active_key]["landmarks"][0]
            opposite_key = "Left" if active_key == "Right" else "Right"
            if opposite_key in self.history and opposite_key not in newly_detected_keys:
                opp_wrist = self.history[opposite_key]["landmarks"][0]
                dist = math.hypot(active_wrist["pixel_x"] - opp_wrist["pixel_x"], active_wrist["pixel_y"] - opp_wrist["pixel_y"])
                if dist < 100:
                    del self.history[opposite_key]

        # Build output dictionary incorporating temporal persistence hold for momentary rotation dropouts
        output_data = {}
        for hand_key in ["Left", "Right"]:
            if hand_key in newly_detected_keys:
                output_data[hand_key] = self.history[hand_key]
            elif hand_key in self.history:
                elapsed = current_time - self.history[hand_key]["last_seen"]
                if elapsed <= self.max_hold_seconds:
                    # Hold last known landmark pose during steep rotation
                    held_data = dict(self.history[hand_key])
                    held_data["held"] = True
                    output_data[hand_key] = held_data
                else:
                    # Expire after max hold duration
                    del self.history[hand_key]

        return output_data
