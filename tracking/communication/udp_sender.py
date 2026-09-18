import json
import socket
import logging

class UDPSender:
    """High-speed non-blocking UDP socket sender for streaming 6DoF hand pose packets to Unity."""

    def __init__(self, host: str = "127.0.0.1", port: int = 5005):
        self.host = host
        self.port = port
        self.sock = None
        self._init_socket()

    def _init_socket(self):
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            logging.info(f"UDP Sender initialized target: {self.host}:{self.port}")
        except Exception as e:
            logging.error(f"Failed to create UDP socket: {e}")
            self.sock = None

    def send_packet(self, payload: dict) -> bool:
        """Transmits JSON payload dictionary over UDP to Unity."""
        if self.sock is None or not payload:
            return False

        try:
            json_bytes = json.dumps(payload).encode("utf-8")
            self.sock.sendto(json_bytes, (self.host, self.port))
            return True
        except Exception as e:
            logging.warning(f"UDP packet transmission warning: {e}")
            return False

    def close(self):
        """Closes UDP socket resources."""
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None
