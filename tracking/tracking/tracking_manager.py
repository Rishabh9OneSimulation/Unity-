import time
import math
from .hand_state import HandState
from .ownership_logic import OwnershipLogic
from .recovery_gate import RecoveryGate
from hands.gesture_detector import GestureDetector
from hands.grip_position import GripPosition
from calibration.ready_pose_calibration import ReadyPoseCalibration
from calibration.workspace_mapping import WorkspaceMapping
from filters.position_filter import PositionFilter3D
from filters.rotation_filter import RotationFilter
from filters.needle_rotation_filter import NeedleRotationFilter

class TrackingManager:
    """Master Pipeline Coordinator unifying gesture recognition, calibration, filters, and tool ownership."""

    def __init__(self, acquisition_settings=None):
        self.gesture_detector = GestureDetector()
        acquisition = acquisition_settings or {}
        self.calibration = ReadyPoseCalibration(
            stability_sec=acquisition.get("stability_required_sec", 0.4),
            min_separation_ratio=acquisition.get("min_hand_separation_ratio", 0.08),
            max_separation_ratio=acquisition.get("max_hand_separation_ratio", 0.90))
        self.workspace_mapper = WorkspaceMapping()
        self.ownership = OwnershipLogic()

        # Filters per hand
        self.pos_filters = {
            "Left": PositionFilter3D(),
            "Right": PositionFilter3D()
        }
        self.rot_filters = {
            "Left": RotationFilter(),
            "Right": NeedleRotationFilter()
        }

        self.last_time = time.time()
        self.recovery = {hand: RecoveryGate() for hand in ("Left", "Right")}
        self.last_output = {}
        self.grip_positions = {hand: GripPosition(hand) for hand in ("Left", "Right")}

    def process_frame(self, hands_data: dict) -> dict:
        """Processes 3D hand poses through complete medical simulator pipeline."""
        current_time = time.time()
        dt = max(0.001, current_time - self.last_time)
        self.last_time = current_time

        # Process Ready Pose Calibration
        is_calibrated = self.calibration.process(hands_data)

        # Update Ownership
        left_tracked = "Left" in hands_data
        right_tracked = "Right" in hands_data
        ownership_status = self.ownership.update_ownership(is_calibrated, left_tracked, right_tracked)

        f_w = hands_data.get("frame_width", 1280)
        f_h = hands_data.get("frame_height", 720)

        processed_hands = {}
        for hand_key in ["Left", "Right"]:
            if hand_key in hands_data:
                h_info = hands_data[hand_key]
                landmarks = h_info.get("landmarks", [])
                palm_center = h_info.get("palm_center")
                orientation = h_info.get("orientation")
                bounds = None
                if landmarks and all(math.isfinite(p.get(k, float("nan")))
                                     for p in landmarks for k in ("x", "y")):
                    bounds = [min(p["x"] for p in landmarks), min(p["y"] for p in landmarks),
                              max(p["x"] for p in landmarks), max(p["y"] for p in landmarks)]

                # Tool ownership status for this hand
                owns_tool = ownership_status["ownsProbe"] if hand_key == "Left" else ownership_status["ownsNeedle"]

                # A replayed observation cannot confirm a live grip for either tool.
                # Unity freezes control while retaining the saved calibration.
                was_paused = self.recovery[hand_key].paused
                if not self.recovery[hand_key].accept(h_info, current_time,
                                                      frame_width=f_w, frame_height=f_h,
                                                      hand_label=hand_key):
                    self.grip_positions[hand_key].pause()
                    if hand_key == "Left":
                        self.gesture_detector.cancel_probe_release()
                    if hand_key == "Right" and not was_paused:
                        self.rot_filters["Right"].pause()
                        self.gesture_detector.needle_detector.reset()
                    processed_hands[hand_key] = dict(self.last_output.get(hand_key, {}),
                        tracked=False, gesture="none", imageBounds=bounds)
                    processed_hands[hand_key]["ownsProbe" if hand_key == "Left" else "ownsNeedle"] = owns_tool
                    continue

                # One-frame transition signal from the recovery gate.
                just_recovered = self.recovery[hand_key].recovery_confirmed

                needle_quat = None
                if hand_key == "Right":
                    q = orientation.get("quaternion") if orientation else None
                    needle_quat = NeedleRotationFilter.normalize(
                        [q.get(k, 0.0) for k in ("x", "y", "z", "w")] if q else None)
                    if (h_info.get("held", False) or needle_quat is None or
                            len(landmarks) < 21 or palm_center is None):
                        self.rot_filters["Right"].pause()
                        self.gesture_detector.needle_detector.reset()
                        processed_hands["Right"] = {"tracked": False, "gesture": "none", "ownsNeedle": owns_tool}
                        continue

                # 1. Gesture Recognition
                gesture = self.gesture_detector.detect_gesture(
                    landmarks, hand_key, hands_data.get("frame_width", 1280),
                    hands_data.get("frame_height", 720), now=current_time)

                # 2. Workspace Mapping
                raw_pos = self.workspace_mapper.map_point(palm_center)

                # 3. 1 Euro Position Filter — no additional recovery blend.
                # The existing filter history and Unity hand-anchor smoothing
                # prevent position snapping after tracking loss.
                filtered_pos = self.pos_filters[hand_key].filter(raw_pos, dt)

                # 4. Slerp Rotation Filter
                raw_quat = [0.0, 0.0, 0.0, 1.0]
                if orientation and orientation.get("quaternion"):
                    q = orientation["quaternion"]
                    raw_quat = [q["x"], q["y"], q["z"], q["w"]]

                if hand_key == "Right":
                    filtered_quat = self.rot_filters["Right"].filter(
                        needle_quat, dt, recovery_confirmed=just_recovered)
                else:
                    filtered_quat = self.rot_filters["Left"].filter(raw_quat)

                # Tool ownership assignment
                owns_tool = ownership_status["ownsProbe"] if hand_key == "Left" else ownership_status["ownsNeedle"]

                processed_hands[hand_key] = {
                    "tracked": True,
                    "confidence": round(float(h_info.get("confidence", 0.95)), 2),
                    "position": filtered_pos,
                    "rotation": filtered_quat,
                    "gesture": gesture,
                    "ownsProbe" if hand_key == "Left" else "ownsNeedle": owns_tool
                }
                processed_hands[hand_key]["imageBounds"] = bounds
                # Keep following the palm during an unconfirmed probe release,
                # but do not learn spread fingertips as a new holding offset.
                attachment_gesture = "open" if (hand_key == "Left" and
                    self.gesture_detector.probe_release_pending) else gesture
                grip_position = self.grip_positions[hand_key].update(
                    landmarks, palm_center, filtered_pos, self.workspace_mapper, attachment_gesture, dt)
                if grip_position is not None:
                    processed_hands[hand_key]["gripPosition"] = grip_position
                self.last_output[hand_key] = processed_hands[hand_key]

        for hand_key in ("Left", "Right"):
            if hand_key not in hands_data:
                self.grip_positions[hand_key].pause()
                if hand_key == "Left":
                    self.gesture_detector.cancel_probe_release()
                if hand_key == "Right" and not self.recovery[hand_key].paused:
                    self.rot_filters["Right"].pause()
                    self.gesture_detector.needle_detector.reset()
                self.recovery[hand_key].pause()

        processed_hands["isCalibrated"] = is_calibrated
        processed_hands["timestamp"] = current_time

        return processed_hands
