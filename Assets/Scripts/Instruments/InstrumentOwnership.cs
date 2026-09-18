using MedicalSimulator.Tracking;
using UnityEngine;

namespace MedicalSimulator.Instruments
{
    public class InstrumentOwnership : MonoBehaviour
    {
        [SerializeField] private TrackingManager trackingManager;
        [SerializeField] private GameObject probeGameObject;
        [SerializeField] private GameObject needleGameObject;

        private void Start()
        {
            // Ensure 3D Probe & Needle are always visible in scene
            if (probeGameObject != null) probeGameObject.SetActive(true);
            if (needleGameObject != null) needleGameObject.SetActive(true);
        }

        private void Update()
        {
            // Keep both 3D models visible on screen so they never disappear
            if (probeGameObject != null && !probeGameObject.activeSelf)
            {
                probeGameObject.SetActive(true);
            }

            if (needleGameObject != null && !needleGameObject.activeSelf)
            {
                needleGameObject.SetActive(true);
            }
        }
    }
}
