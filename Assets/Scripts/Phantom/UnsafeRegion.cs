using System;
using UnityEngine;

namespace MedicalSimulator.Phantom
{
    public class UnsafeRegion : MonoBehaviour
    {
        public event Action<string> OnUnsafeRegionPunctured;

        [SerializeField] private string regionName = "Critical Vessel";

        private void OnTriggerEnter(Collider other)
        {
            if (other.CompareTag("NeedleTip"))
            {
                Debug.LogWarning($"[UnsafeRegion] Warning: Punctured unsafe region '{regionName}'!");
                OnUnsafeRegionPunctured?.Invoke(regionName);
            }
        }
    }
}
