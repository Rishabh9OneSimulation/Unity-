import os
import warnings

# Suppress C++ Caffe/Abseil/TensorFlow Lite internal logging & Python deprecation warnings
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
os.environ['GLOG_minloglevel'] = '2'
warnings.filterwarnings('ignore')

import cv2
import sys
import logging
import time
from config.settings import Config
from camera.camera_capture import CameraCapture 
from hands.hand_detector import HandDetector
from hands.landmark_processor import LandmarkProcessor
from hands.palm_pose import PalmPose
from hands.hand_orientation import HandOrientation
from tracking.tracking_manager import TrackingManager
from communication.pose_packet import PosePacket
from communication.udp_sender import UDPSender

def main():
    logging.info("Initializing ONE Simulation Master Tracking Engine...")
    
    config = Config()
    camera = CameraCapture(
        camera_index=config.camera_index,
        width=config.camera_width,
        height=config.camera_height,
        target_fps=config.target_fps,
        flip_horizontal=config.flip_horizontal
    )

    if not camera.start():
        logging.error("Failed to start camera capture. Exiting.")
        sys.exit(1)

    detector = HandDetector(
        max_num_hands=config.data.get("tracking", {}).get("max_hands", 2),
        min_detection_confidence=config.data.get("tracking", {}).get("min_detection_confidence", 0.5),
        min_tracking_confidence=config.data.get("tracking", {}).get("min_tracking_confidence", 0.5),
        model_complexity=config.data.get("tracking", {}).get("model_complexity", 1)
    )
    processor = LandmarkProcessor()
    palm_calculator = PalmPose()
    orientation_calculator = HandOrientation()
    tracking_manager = TrackingManager(acquisition_settings=config.data.get("acquisition", {}))

    # UDP Sender for Unity Streaming
    udp_host = config.udp_host
    udp_port = config.udp_port
    udp_sender = UDPSender(host=udp_host, port=udp_port)

    window_name = "ONE Simulation - Medical Tracking Engine (Press 'Q' or 'ESC' to exit)"
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)

    try:
        while True:
            ret, frame = camera.read_frame()
            if not ret or frame is None:
                continue

            # 1. MediaPipe Hand Detector
            results = detector.process(frame)
            hands_data = processor.extract_landmarks(results, camera.actual_width, camera.actual_height)
            hands_data["timestamp"] = time.time()
            hands_data["frame_width"] = camera.actual_width
            hands_data["frame_height"] = camera.actual_height

            # 2. Draw visual landmarks overlay
            detector.draw_landmarks(frame, results)

            # 3. Palm Pose & Orientation calculation
            for label in ["Left", "Right"]:
                if label in hands_data:
                    lm_list = hands_data[label]["landmarks"]
                    palm_center = palm_calculator.compute_palm_center(
                        lm_list, hand_label=label, frame_width=camera.actual_width,
                        frame_height=camera.actual_height)
                    orientation = orientation_calculator.compute_orientation(
                        lm_list,
                        hand_label=label,
                        frame_width=camera.actual_width,
                        frame_height=camera.actual_height
                    )

                    hands_data[label]["palm_center"] = palm_center
                    hands_data[label]["orientation"] = orientation

                    if palm_center and orientation:
                        detector.draw_palm_pose_and_axes(frame, palm_center, orientation, hand_label=label)

            # 4. Tracking Manager (Gesture, Calibration, Filters & Ownership)
            processed_hands = tracking_manager.process_frame(hands_data)

            # Sync calibrated baseline palm scale to depth calculator
            if tracking_manager.calibration.is_calibrated:
                for lbl in ["Left", "Right"]:
                    c_scale = tracking_manager.calibration.get_calibrated_scale(lbl)
                    if c_scale:
                        palm_calculator.set_reference_scale(lbl, c_scale)

            # 5. Format PosePacket & Stream over UDP to Unity
            payload = PosePacket.create_payload(processed_hands)
            udp_sent = udp_sender.send_packet(payload)

            # 6. Draw status dashboard
            fps_text = f"FPS: {camera.current_fps:.1f} | Res: {camera.actual_width}x{camera.actual_height} | UDP: {udp_host}:{udp_port}"
            cv2.putText(frame, fps_text, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 0), 2, cv2.LINE_AA)

            left_info = hands_data.get("Left")
            left_proc = processed_hands.get("Left", {})
            left_gest = left_proc.get("gesture", "none")
            left_pos = left_proc.get("position", [0.0, 0.0, 0.0])
            left_z_str = f" Z:{left_pos[2]:+.2f}m" if left_info else ""
            left_status = f"{'HOLD' if left_info.get('held') else 'TRACKED'} [{left_gest.upper()}]{left_z_str}" if left_info else "NOT DETECTED"

            right_info = hands_data.get("Right")
            right_proc = processed_hands.get("Right", {})
            right_gest = right_proc.get("gesture", "none")
            right_pos = right_proc.get("position", [0.0, 0.0, 0.0])
            right_z_str = f" Z:{right_pos[2]:+.2f}m" if right_info else ""
            right_status = f"{'HOLD' if right_info.get('held') else 'TRACKED'} [{right_gest.upper()}]{right_z_str}" if right_info else "NOT DETECTED"

            status_text = f"Left (Probe): {left_status} | Right (Needle): {right_status}"
            cv2.putText(frame, status_text, (20, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2, cv2.LINE_AA)

            workspace_hint = ("Working distance calibrated - reference saved" if tracking_manager.calibration.is_calibrated
                              else "Hold both hands steady at a comfortable distance; keep all fingers in view")
            cv2.putText(frame, workspace_hint, (20, 105), cv2.FONT_HERSHEY_SIMPLEX,
                        0.55, (255, 255, 255), 1, cv2.LINE_AA)

            cv2.imshow(window_name, frame)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord('q'), ord('Q'), 27):  # 27 is ESC key
                logging.info("Exit key pressed. Shutting down...")
                break

    except KeyboardInterrupt:
        logging.info("Keyboard interrupt received. Shutting down...")
    finally:
        udp_sender.close()
        detector.close()
        camera.release()

if __name__ == "__main__":
    main()
