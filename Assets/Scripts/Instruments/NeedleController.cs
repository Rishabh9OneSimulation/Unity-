using MedicalSimulator.Hands;
using UnityEngine;

namespace MedicalSimulator.Instruments
{
    public class NeedleController : MonoBehaviour
    {
        [Header("Anchor Reference")]
        [SerializeField] private HandAnchor rightHandAnchor;
        [SerializeField] private Transform gripPoint;
        [Tooltip("Holding point in model-local coordinates, used when no child Grip Point is assigned. Zero preserves the model origin.")]
        [SerializeField] private Vector3 localGripPosition = Vector3.zero;
        [SerializeField] private Transform needleTip;

        [Header("Gesture Control")]
        [Tooltip("Allowed gestures to control the needle (e.g. grab, pinch).")]
        [SerializeField] private string[] allowedGestures = new string[] { "grab", "pinch" };

        [Header("Grip Calibration")]
        [Tooltip("Calibrate once from a steady neutral hand pose and the pre-Play scene orientation. Keep that grip through tracking loss and gesture changes until explicitly recalibrated.")]
        [SerializeField] private bool calibrateGripOnAcquisition = true;
        [SerializeField] private GripRotationCalibration gripCalibration = new GripRotationCalibration();
        [Tooltip("Use a steady precision pinch for the initial needle reference. After calibration, all allowed grips can control it without redefining that reference.")]
        [SerializeField] private bool requirePinchForInitialCalibration = true;

        [Header("Manual Orientation (when grip calibration is disabled)")]
        [Tooltip("Applies the manual rotation offset only when automatic grip calibration is disabled.")]
        [SerializeField] private bool applyRotationOffset = true;

        [Tooltip("Rotation offset in Euler degrees (default (180, 0, 0) inverts top with bottom).")]
        [SerializeField] private Vector3 rotationOffset = new Vector3(180f, 0f, 0f);

        [Tooltip("Position offset in local hand space.")]
        [SerializeField] private Vector3 positionOffset = Vector3.zero;

        [SerializeField] private MedicalSimulator.Tracking.TrackingManager trackingManager;

        private Quaternion sceneGripRotation;

        public Transform NeedleTip => needleTip != null ? needleTip : transform;
        public bool IsGripCalibrated => calibrateGripOnAcquisition && gripCalibration.IsCalibrated;
        public bool IsAcquiringGrip => calibrateGripOnAcquisition && gripCalibration.IsAcquiring;
        public bool IsGripControlActive => calibrateGripOnAcquisition && gripCalibration.IsControlling;
        public bool NeedsPinchCalibration => calibrateGripOnAcquisition &&
            requirePinchForInitialCalibration && !gripCalibration.IsCalibrated;

        private void Awake()
        {
            sceneGripRotation = transform.rotation;
            gripCalibration.Reset();
            FindAnchor();
        }

        private void OnEnable()
        {
            FindAnchor();
        }

        private void OnDisable()
        {
            gripCalibration.Pause();
        }

        [ContextMenu("Recalibrate Grip to Scene Pose (Play Mode)")]
        public void RecalibrateGrip()
        {
            if (!Application.isPlaying) return;
            transform.rotation = sceneGripRotation;
            gripCalibration.Reset();
        }

        private void FindAnchor()
        {
            if (rightHandAnchor == null)
            {
                var rhc = Object.FindAnyObjectByType<RightHandController>(); 
                if (rhc != null) rightHandAnchor = rhc.GetComponent<HandAnchor>();
            }

            if (trackingManager == null)
            {
                trackingManager = Object.FindAnyObjectByType<MedicalSimulator.Tracking.TrackingManager>();
            }
        }

        private void LateUpdate()
        {
            if (rightHandAnchor == null || trackingManager == null) FindAnchor();

            var pose = trackingManager != null ? trackingManager.CurrentPacket?.rightHand : null;
            bool canControl = rightHandAnchor != null && rightHandAnchor.IsTracked &&
                pose != null && pose.tracked && GripRotationCalibration.IsValidRotation(pose.rotation) &&
                IsGestureAllowed(trackingManager.RightGesture);
            Quaternion baseRotation = rightHandAnchor != null ? rightHandAnchor.transform.rotation : Quaternion.identity;
            Quaternion finalRotation;
            if (calibrateGripOnAcquisition)
            {
                // A fist must not silently become the neutral reference for a
                // later precision pinch. This gate applies only to first capture.
                if (NeedsPinchCalibration && !string.Equals(trackingManager?.RightGesture,
                    "pinch", System.StringComparison.OrdinalIgnoreCase))
                    canControl = false;
                if (!gripCalibration.TryGetRotation(baseRotation, transform.rotation, canControl,
                    rightHandAnchor != null ? rightHandAnchor.PoseVersion : 0, Time.unscaledTime, out finalRotation,
                    rightHandAnchor != null ? rightHandAnchor.LatestRotation : baseRotation))
                    return;
            }
            else
            {
                gripCalibration.Pause();
                if (!canControl) return;
                finalRotation = applyRotationOffset
                    ? baseRotation * Quaternion.Euler(rotationOffset)
                    : baseRotation;
            }

            transform.rotation = finalRotation;
            Vector3 gripOffset = Vector3.zero;
            if (trackingManager.UsesFingerGripPosition(pose))
                gripOffset = gripPoint != null && gripPoint.IsChildOf(transform)
                    ? gripPoint.position - transform.position
                    : transform.TransformVector(localGripPosition);
            transform.position = rightHandAnchor.transform.position + finalRotation * positionOffset - gripOffset;
        }

        private bool IsGestureAllowed(string gesture)
        {
            if (string.IsNullOrEmpty(gesture)) return false;
            if (string.Equals(gesture, "open", System.StringComparison.OrdinalIgnoreCase)) return false;

            if (allowedGestures == null || allowedGestures.Length == 0) return true;

            for (int i = 0; i < allowedGestures.Length; i++)
            {
                if (string.Equals(allowedGestures[i], gesture, System.StringComparison.OrdinalIgnoreCase))
                    return true;
            }

            // Once grip is calibrated, allow neutral posture so slight fingertip separation does not freeze the needle  
            if (IsGripCalibrated && string.Equals(gesture, "neutral", System.StringComparison.OrdinalIgnoreCase))
                return true;

            return false;
        }
    }
}

