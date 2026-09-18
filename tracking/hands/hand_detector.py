import cv2
import logging
import numpy as np
import mediapipe as mp
from ultralytics import YOLO

class HandDetector:
    """Hybrid Hand Detector combining YOLOv8 bounding-box tracking with MediaPipe 3D Landmarking."""

    def __init__(self, static_image_mode: bool = False, max_num_hands: int = 2,
                 min_detection_confidence: float = 0.2, min_tracking_confidence: float = 0.2,
                 model_complexity: int = 1, use_yolo: bool = True):
        self.max_num_hands = max_num_hands
        self.min_detection_confidence = min_detection_confidence
        self.min_tracking_confidence = min_tracking_confidence
        self.model_complexity = model_complexity
        self.use_yolo = use_yolo

        # 1. MediaPipe Hands initialization
        self.mp_hands = mp.solutions.hands
        self.mp_drawing = mp.solutions.drawing_utils
        self.mp_drawing_styles = mp.solutions.drawing_styles

        self.hands = self.mp_hands.Hands(
            static_image_mode=static_image_mode,
            max_num_hands=self.max_num_hands,
            model_complexity=self.model_complexity,
            min_detection_confidence=self.min_detection_confidence,
            min_tracking_confidence=self.min_tracking_confidence
        )

        # 2. YOLOv8 Model Initialization
        self.yolo_model = None
        if self.use_yolo:
            try:
                logging.info("Initializing YOLOv8 Hand Detector Engine...")
                self.yolo_model = YOLO("yolov8n.pt")
                # Warmup inference
                dummy = np.zeros((320, 320, 3), dtype=np.uint8)
                self.yolo_model(dummy, verbose=False)
                logging.info("YOLOv8 Engine initialized successfully.")
            except Exception as e:
                logging.warning(f"YOLOv8 initialization warning: {e}. Falling back to standard MediaPipe.")
                self.yolo_model = None

    def process(self, frame_bgr):
        """Processes BGR frame using MediaPipe 3D landmarking."""
        if frame_bgr is None:
            return None

        # Convert BGR to RGB for MediaPipe
        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        frame_rgb.flags.writeable = False

        # Run MediaPipe 3D Landmarking pass
        results = self.hands.process(frame_rgb)
        return results

    def draw_landmarks(self, frame_bgr, results):
        """Draws 21 hand landmarks, skeleton connections, and left/right labels on BGR frame."""
        if results is None or not results.multi_hand_landmarks:
            return frame_bgr

        for hand_landmarks, handedness in zip(results.multi_hand_landmarks, results.multi_handedness):
            label = handedness.classification[0].label
            score = handedness.classification[0].score

            # Draw hand skeleton connections and joints
            self.mp_drawing.draw_landmarks(
                frame_bgr,
                hand_landmarks,
                self.mp_hands.HAND_CONNECTIONS,
                self.mp_drawing_styles.get_default_hand_landmarks_style(),
                self.mp_drawing_styles.get_default_hand_connections_style()
            )

            # Draw hand label (Left/Right) at wrist (Landmark 0)
            h, w, _ = frame_bgr.shape
            wrist_x = int(hand_landmarks.landmark[0].x * w)
            wrist_y = int(hand_landmarks.landmark[0].y * h)
            
            text = f"{label} ({score:.2f})"
            color = (0, 255, 0) if label == "Right" else (255, 165, 0) # Green for Right, Orange for Left
            cv2.putText(frame_bgr, text, (wrist_x - 30, wrist_y - 20),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2, cv2.LINE_AA)

        return frame_bgr

    def draw_palm_pose_and_axes(self, frame_bgr, palm_center: dict, orientation: dict, hand_label: str = "Right"):
        """Draws 3D Palm Center centroid and 3D coordinate axes (Red=X, Green=Y, Blue=Z)."""
        if frame_bgr is None or palm_center is None or orientation is None:
            return frame_bgr

        cx, cy = palm_center["pixel_x"], palm_center["pixel_y"]

        # Draw Palm Center Centroid Point
        cv2.circle(frame_bgr, (cx, cy), 6, (255, 255, 255), -1, cv2.LINE_AA)
        cv2.circle(frame_bgr, (cx, cy), 9, (0, 255, 255), 2, cv2.LINE_AA)

        # Extract local 3D axes
        axis_x = orientation["axes"]["x"]
        axis_y = orientation["axes"]["y"]
        axis_z = orientation["axes"]["z"]

        scale = 50.0  # Axis line length in pixels
        x_end = (int(cx + axis_x[0] * scale), int(cy + axis_x[1] * scale))
        y_end = (int(cx + axis_y[0] * scale), int(cy + axis_y[1] * scale))
        z_end = (int(cx + axis_z[0] * scale), int(cy + axis_z[1] * scale))

        # Draw RGB 3D Axes: Red = X (Transverse), Green = Y (Forward), Blue = Z (Normal)
        cv2.line(frame_bgr, (cx, cy), x_end, (0, 0, 255), 3, cv2.LINE_AA)  # Red = X
        cv2.line(frame_bgr, (cx, cy), y_end, (0, 255, 0), 3, cv2.LINE_AA)  # Green = Y
        cv2.line(frame_bgr, (cx, cy), z_end, (255, 0, 0), 3, cv2.LINE_AA)  # Blue = Z

        # Draw Euler Angles text readout
        e = orientation["euler_deg"]
        euler_text = f"{hand_label} R:{e['roll']:.0f} P:{e['pitch']:.0f} Y:{e['yaw']:.0f}"
        offset_y = cy + 45 if hand_label == "Right" else cy + 65
        cv2.putText(frame_bgr, euler_text, (cx - 60, offset_y),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)

        return frame_bgr

    def close(self):
        """Releases MediaPipe resources."""
        if self.hands:
            self.hands.close()
