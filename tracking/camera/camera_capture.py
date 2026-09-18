import cv2
import time
import logging
import threading

logging.basicConfig(level=logging.INFO, format="[%(asctime)s] [%(levelname)s] %(message)s")

class CameraCapture:
    """Manages OpenCV webcam video capture with dedicated background thread to eliminate all buffer lag."""

    def __init__(self, camera_index: int = 0, width: int = 1280, height: int = 720, target_fps: int = 30, flip_horizontal: bool = True):
        self.camera_index = camera_index
        self.requested_width = width
        self.requested_height = height
        self.target_fps = target_fps
        self.flip_horizontal = flip_horizontal

        self.cap = None
        self.actual_width = 0
        self.actual_height = 0
        self.actual_fps = 0.0

        self.prev_frame_time = 0.0
        self.current_fps = 0.0

        # Dedicated background capture thread to ensure zero buffer delay
        self.latest_frame = None
        self.lock = threading.Lock()
        self.running = False
        self.capture_thread = None
        self.new_frame_event = threading.Event()

    def start(self) -> bool:
        """Opens camera capture device and starts background worker thread."""
        logging.info(f"Opening camera index {self.camera_index}...")
        self.cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)

        if not self.cap.isOpened():
            self.cap = cv2.VideoCapture(self.camera_index)

        if not self.cap.isOpened():
            logging.error(f"Failed to open camera at index {self.camera_index}.")
            return False

        # Configure driver to buffer minimal frames
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.requested_width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.requested_height)
        self.cap.set(cv2.CAP_PROP_FPS, self.target_fps)

        self.actual_width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.actual_height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.actual_fps = self.cap.get(cv2.CAP_PROP_FPS)

        logging.info(f"Camera ready: {self.actual_width}x{self.actual_height} @ {self.actual_fps} FPS.")
        self.prev_frame_time = time.time()

        # Start background capture thread
        self.running = True
        self.capture_thread = threading.Thread(target=self._capture_worker, daemon=True)
        self.capture_thread.start()

        # Wait up to 1 second for first live frame
        start_wait = time.time()
        while self.latest_frame is None and (time.time() - start_wait < 1.0):
            time.sleep(0.01)

        return True

    def _capture_worker(self):
        """Continuously pulls newest camera frames into latest_frame, immediately dropping stale frames."""
        while self.running:
            if self.cap is None or not self.cap.isOpened():
                break

            ret, frame = self.cap.read()
            if not ret or frame is None:
                time.sleep(0.002)
                continue

            if self.flip_horizontal:
                frame = cv2.flip(frame, 1)

            with self.lock:
                self.latest_frame = frame
            self.new_frame_event.set()

    def read_frame(self, timeout: float = 0.05):
        """Returns the freshest live real-time camera frame with zero buffer lag."""
        self.new_frame_event.wait(timeout)
        self.new_frame_event.clear()

        with self.lock:
            if self.latest_frame is None:
                return False, None
            frame = self.latest_frame.copy()

        curr_time = time.time()
        delta = curr_time - self.prev_frame_time
        if delta > 0:
            self.current_fps = 1.0 / delta
        self.prev_frame_time = curr_time

        return True, frame

    def release(self):
        """Stops capture thread and releases camera resources."""
        self.running = False
        if self.capture_thread is not None and self.capture_thread.is_alive():
            try:
                self.capture_thread.join(timeout=0.5)
            except Exception:
                pass
            self.capture_thread = None

        if self.cap is not None:
            logging.info("Releasing camera capture resources...")
            try:
                self.cap.release()
            except BaseException:
                pass
            self.cap = None
        cv2.destroyAllWindows()
