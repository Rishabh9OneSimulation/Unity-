using UnityEngine;

namespace MedicalSimulator.Phantom
{
    public class AnatomyRegion : MonoBehaviour
    {
        [SerializeField] private string regionName = "General Tissue";
        public string RegionName => regionName;
    }
}
