using System;
using UnityEngine;

namespace MedicalSimulator.Phantom
{
    public class TargetRegion : MonoBehaviour
    {
        public event Action OnTargetHit;

        private void OnTriggerEnter(Collider other)
        {
            if (other.CompareTag("NeedleTip"))
            {
                Debug.Log("[TargetRegion] Target lesion hit successfully!");
                OnTargetHit?.Invoke();
            }
        }
    }
}
