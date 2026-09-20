import json
import time

class PosePacket:
    """Formats processed 6DoF hand state into standardized Unity UDP JSON payload."""

    @staticmethod
    def create_payload(processed_hands: dict) -> dict:
        """Constructs exact payload dictionary with per-hand details and explicit top-level gesture mappings."""
        payload = {}

        left_h = processed_hands.get("Left")
        right_h = processed_hands.get("Right")

        left_gesture = left_h.get("gesture", "none") if left_h else "none"
        right_gesture = right_h.get("gesture", "none") if right_h else "none"

        # Explicit per-hand gesture fields at top-level
        payload["leftGesture"] = left_gesture
        payload["rightGesture"] = right_gesture
        payload["isCalibrated"] = processed_hands.get("isCalibrated", False)
        payload["timestamp"] = round(processed_hands.get("timestamp", time.time()), 4)

        if left_h:
            payload["leftHand"] = {
                "tracked": left_h.get("tracked", True),
                "confidence": left_h.get("confidence", 0.95),
                "position": left_h.get("position", [0.0, 0.0, 0.0]),
                "rotation": left_h.get("rotation", [0.0, 0.0, 0.0, 1.0]),
                "gesture": left_gesture,
                "ownsProbe": left_h.get("ownsProbe", False)
            }
            payload["leftHand"]["imageBounds"] = left_h.get("imageBounds")
            if left_h.get("gripPosition") is not None:
                payload["leftHand"]["gripPosition"] = left_h["gripPosition"]

        if right_h:
            payload["rightHand"] = {
                "tracked": right_h.get("tracked", True),
                "confidence": right_h.get("confidence", 0.95),
                "position": right_h.get("position", [0.0, 0.0, 0.0]),
                "rotation": right_h.get("rotation", [0.0, 0.0, 0.0, 1.0]),
                "gesture": right_gesture,
                "ownsNeedle": right_h.get("ownsNeedle", False)
            }
            payload["rightHand"]["imageBounds"] = right_h.get("imageBounds")
            if right_h.get("gripPosition") is not None:
                payload["rightHand"]["gripPosition"] = right_h["gripPosition"]

        return payload

    @staticmethod
    def to_json(processed_hands: dict) -> str:
        """Converts processed hands payload to formatted JSON string."""
        return json.dumps(PosePacket.create_payload(processed_hands), indent=2)
