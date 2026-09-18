using MedicalSimulator.Tracking;
using UnityEngine;

namespace MedicalSimulator.UI
{
    public class TrackingStatusUI : MonoBehaviour
    {
        [SerializeField] private TrackingManager trackingManager;

        private void Update()
        {
            if (trackingManager == null || trackingManager.CurrentPacket == null) return;
            // UI Status Update binding
        }
    }
}
