using MedicalSimulator.Tracking;
using UnityEngine;

namespace MedicalSimulator.Hands
{
    public class RightHandController : MonoBehaviour
    {
        [SerializeField] private TrackingManager trackingManager;
        [SerializeField] private HandAnchor rightHandAnchor;

        private void Awake()
        {
            if (trackingManager == null) trackingManager = Object.FindAnyObjectByType<TrackingManager>();
            if (rightHandAnchor == null) rightHandAnchor = GetComponent<HandAnchor>();
        }

        private void OnEnable()
        {
            if (trackingManager == null) trackingManager = Object.FindAnyObjectByType<TrackingManager>();
            if (trackingManager != null)
                trackingManager.OnRightHandUpdated += HandleRightHandUpdated;
        }

        private void OnDisable()
        {
            if (trackingManager != null)
                trackingManager.OnRightHandUpdated -= HandleRightHandUpdated;
        }

        private void HandleRightHandUpdated(HandPose pose, Vector3 pos, Quaternion rot)
        {
            if (rightHandAnchor == null) rightHandAnchor = GetComponent<HandAnchor>();
            if (rightHandAnchor != null)
            {
                rightHandAnchor.UpdatePose(pos, rot, pose.tracked);
            }
        }
    }
}
