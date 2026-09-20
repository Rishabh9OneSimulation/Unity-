using MedicalSimulator.Hands;
using UnityEngine;

namespace MedicalSimulator.Instruments
{
    public class ProbeController : MonoBehaviour
    {
        [Header("Anchor Reference")]
        [SerializeField] private HandAnchor leftHandAnchor;
        [SerializeField] private Transform gripPoint;
        [Tooltip("Holding point in model-local coordinates, used when no child Grip Point is assigned. Zero preserves the model origin.")]
        [SerializeField] private Vector3 localGripPosition = Vector3.zero;
        [SerializeField] private Transform contactPoint;

        [Header("Gesture Control")]
        [Tooltip("Allowed gestures to control the probe (e.g. grab, pinch).")]
        [SerializeField] private string[] allowedGestures = new string[] { "grab", "pinch" };

        [Header("Grip Calibration")]
        [Tooltip("Calibrate once from a steady neutral hand pose and the pre-Play scene orientation. Keep that grip through tracking loss and gesture changes until explicitly recalibrated.")]
        [SerializeField] private bool calibrateGripOnAcquisition = true;
        [SerializeField] private GripRotationCalibration gripCalibration = new GripRotationCalibration();

        [Header("Manual Orientation (when grip calibration is disabled)")]
        [Tooltip("Applies the manual rotation offset only when automatic grip calibration is disabled.")]
        [SerializeField] private bool applyRotationOffset = true;

        [Tooltip("Rotation offset in Euler degrees (default calibrated grip: (100, -30, 180)).")]
        [SerializeField] private Vector3 rotationOffset = new Vector3(100f, -30f, 180f);

        [Tooltip("Position offset in local hand space.")]
        [SerializeField] private Vector3 positionOffset = Vector3.zero;

        [SerializeField] private MedicalSimulator.Tracking.TrackingManager trackingManager;

        private Quaternion sceneGripRotation;

        public Transform ContactPoint => contactPoint != null ? contactPoint : transform;
        public bool IsGripCalibrated => calibrateGripOnAcquisition && gripCalibration.IsCalibrated;
        public bool IsAcquiringGrip => calibrateGripOnAcquisition && gripCalibration.IsAcquiring;
        public bool IsGripControlActive => calibrateGripOnAcquisition && gripCalibration.IsControlling;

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
            if (leftHandAnchor == null)
            {
                var lhc = Object.FindAnyObjectByType<LeftHandController>();
                if (lhc != null) leftHandAnchor = lhc.GetComponent<HandAnchor>();
            }

            if (trackingManager == null)
            {
                trackingManager = Object.FindAnyObjectByType<MedicalSimulator.Tracking.TrackingManager>();
            }
        }

        private void LateUpdate()
        {
            if (leftHandAnchor == null || trackingManager == null) FindAnchor();

            var pose = trackingManager != null ? trackingManager.CurrentPacket?.leftHand : null;
            bool canControl = leftHandAnchor != null && leftHandAnchor.IsTracked &&
                pose != null && pose.tracked && GripRotationCalibration.IsValidRotation(pose.rotation) &&
                IsGestureAllowed(trackingManager.LeftGesture);
            Quaternion baseRotation = leftHandAnchor != null ? leftHandAnchor.transform.rotation : Quaternion.identity;
            Quaternion finalRotation;
            if (calibrateGripOnAcquisition)
            {
                if (!gripCalibration.TryGetRotation(baseRotation, transform.rotation, canControl,
                    leftHandAnchor != null ? leftHandAnchor.PoseVersion : 0, Time.unscaledTime, out finalRotation,
                    leftHandAnchor != null ? leftHandAnchor.LatestRotation : baseRotation))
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
            transform.position = leftHandAnchor.transform.position + finalRotation * positionOffset - gripOffset;
        }

        private bool IsGestureAllowed(string gesture)
        {
            if (string.IsNullOrEmpty(gesture)) return false; 
            if (allowedGestures == null || allowedGestures.Length == 0) return true;

            for (int i = 0; i < allowedGestures.Length; i++)
            {
                if (string.Equals(allowedGestures[i], gesture, System.StringComparison.OrdinalIgnoreCase))
                    return true;
            }
            return false;
        }
    }
}

