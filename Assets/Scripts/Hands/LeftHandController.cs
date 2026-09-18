using MedicalSimulator.Tracking;
using UnityEngine;

namespace MedicalSimulator.Hands
{
    public class LeftHandController : MonoBehaviour
    {
        [SerializeField] private TrackingManager trackingManager;
        [SerializeField] private HandAnchor leftHandAnchor;

        private void Awake()
        {
            if (trackingManager == null) trackingManager = Object.FindAnyObjectByType<TrackingManager>();
            if (leftHandAnchor == null) leftHandAnchor = GetComponent<HandAnchor>();
        }

        private void OnEnable()
        {
            if (trackingManager == null) trackingManager = Object.FindAnyObjectByType<TrackingManager>();
            if (trackingManager != null)
                trackingManager.OnLeftHandUpdated += HandleLeftHandUpdated;
        }

        private void OnDisable()
        {
            if (trackingManager != null)
                trackingManager.OnLeftHandUpdated -= HandleLeftHandUpdated;
        }

        private void HandleLeftHandUpdated(HandPose pose, Vector3 pos, Quaternion rot)
        {
            if (leftHandAnchor == null) leftHandAnchor = GetComponent<HandAnchor>();
            if (leftHandAnchor != null)
            {
                leftHandAnchor.UpdatePose(pos, rot, pose.tracked);
            }
        }
    }
}
