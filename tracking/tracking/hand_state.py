from enum import Enum

class HandTrackingStatus(Enum):
    NOT_DETECTED = "NOT_DETECTED"
    TRACKED = "TRACKED"
    HOLD = "HOLD"

class HandState:
    """Tracks state lifecycle for a single hand (Left or Right)."""

    def __init__(self, label: str):
        self.label = label
        self.status = HandTrackingStatus.NOT_DETECTED
        self.confidence = 0.0
        self.last_seen = 0.0

    def update(self, is_tracked: bool, is_held: bool, confidence: float, timestamp: float):
        if is_tracked:
            self.status = HandTrackingStatus.TRACKED
            self.confidence = confidence
            self.last_seen = timestamp
        elif is_held:
            self.status = HandTrackingStatus.HOLD
        else:
            self.status = HandTrackingStatus.NOT_DETECTED
            self.confidence = 0.0
