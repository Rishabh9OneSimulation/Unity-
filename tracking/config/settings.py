import json
import os

class Config:
    """Loads and provides access to tracking configuration parameters."""

    def __init__(self, config_path: str = None):
        if config_path is None:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            config_path = os.path.join(base_dir, "config", "tracking_config.json")
        
        self.config_path = config_path
        self.data = self._load_config()

    def _load_config(self) -> dict:
        if not os.path.exists(self.config_path):
            raise FileNotFoundError(f"Configuration file not found at: {self.config_path}")
        with open(self.config_path, "r", encoding="utf-8") as f:
            return json.load(f)

    @property
    def camera_index(self) -> int:
        return self.data.get("camera", {}).get("index", 0)

    @property
    def camera_width(self) -> int:
        return self.data.get("camera", {}).get("width", 1280)

    @property
    def camera_height(self) -> int:
        return self.data.get("camera", {}).get("height", 720)

    @property
    def target_fps(self) -> int:
        return self.data.get("camera", {}).get("target_fps", 30)

    @property
    def flip_horizontal(self) -> bool:
        return self.data.get("camera", {}).get("flip_horizontal", True)

    @property
    def udp_host(self) -> str:
        return self.data.get("udp", {}).get("host", "127.0.0.1")

    @property
    def udp_port(self) -> int:
        return self.data.get("udp", {}).get("port", 5005)
