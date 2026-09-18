using UnityEngine;

namespace MedicalSimulator.Procedure
{
    public class ProbePlacementManager : MonoBehaviour
    {
        [SerializeField] private Transform probeContactTransform;
        public bool IsProbeInContact { get; private set; }

        public void SetProbeContact(bool inContact)
        {
            IsProbeInContact = inContact;
        }
    }
}
