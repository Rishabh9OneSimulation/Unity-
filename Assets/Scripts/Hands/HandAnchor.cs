using UnityEngine;

namespace MedicalSimulator.Hands
{
    public class HandAnchor : MonoBehaviour
    {
        [Header("Interpolation Settings")]
        [SerializeField] private float smoothSpeed = 35f;
        [Tooltip("Stop treating the last pose as live when tracked packets stop arriving.")]
        [Min(0.01f)] [SerializeField] private float trackingTimeout = 0.3f;

        private Vector3 targetPosition;
        private Quaternion targetRotation;
        private bool isTracked = false;
        private float lastPoseTime = float.NegativeInfinity;

        public bool IsTracked => isTracked && Time.unscaledTime - lastPoseTime <= trackingTimeout;
        public int PoseVersion { get; private set; }
        public Quaternion LatestRotation => targetRotation;

        private void Awake()
        {
            targetPosition = transform.position;
            targetRotation = transform.rotation;
        }

        public void UpdatePose(Vector3 pos, Quaternion rot, bool tracked)
        {
            float rotationMagnitude = Quaternion.Dot(rot, rot);
            if (!tracked || !IsFinite(pos.x) || !IsFinite(pos.y) || !IsFinite(pos.z) ||
                !IsFinite(rotationMagnitude) || rotationMagnitude < 0.000001f)
            {
                isTracked = false;
                return;
            }

            bool wasTracked = IsTracked;
            targetPosition = pos;
            targetRotation = rot.normalized;
            isTracked = tracked;
            if (tracked)
            {
                lastPoseTime = Time.unscaledTime;
                PoseVersion++;
                // The first live rotation must not interpolate from the anchor's
                // unrelated scene pose while the instrument measures its grip.
                if (!wasTracked)
                    transform.rotation = targetRotation;
            }
        }

        private static bool IsFinite(float value)
        {
            return !float.IsNaN(value) && !float.IsInfinity(value);
        }

        private void Update()
        {
            // Smoothly move towards target position when tracked or updated
            if (IsTracked)
            {
                transform.position = Vector3.Lerp(transform.position, targetPosition, Time.deltaTime * smoothSpeed);
                transform.rotation = Quaternion.Slerp(transform.rotation, targetRotation, Time.deltaTime * smoothSpeed);
            }
        }
    }
}
