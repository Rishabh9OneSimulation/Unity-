import json
import os
import logging

class CalibrationStore:
    """Manages loading and saving workspace calibration parameters."""

    def __init__(self, filepath: str = "config/calibration_data.json"):
        self.filepath = filepath
        self.data = self.load()

    def load(self) -> dict:
        if os.path.exists(self.filepath):
            try:
                with open(self.filepath, "r") as f:
                    return json.load(f)
            except Exception as e:
                logging.warning(f"Failed to load calibration store: {e}")
        return {
            "scale_x": 1.0,
            "scale_y": 1.0,
            "scale_z": 1.0,
            "offset_x": 0.0,
            "offset_y": 0.0,
            "offset_z": 0.0
        }

    def save(self, data: dict) -> bool:
        try:
            os.makedirs(os.path.dirname(self.filepath), exist_ok=True)
            with open(self.filepath, "w") as f:
                json.dump(data, f, indent=2)
            self.data = data
            return True
        except Exception as e:
            logging.error(f"Failed to save calibration store: {e}")
            return False
