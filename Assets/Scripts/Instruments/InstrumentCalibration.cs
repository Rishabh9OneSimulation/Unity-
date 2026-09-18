using UnityEngine;

namespace MedicalSimulator.Instruments
{
    public class InstrumentCalibration : MonoBehaviour
    {
        [Header("Calibration Offsets")]
        [SerializeField] private Vector3 probePositionOffset = Vector3.zero;
        [SerializeField] private Vector3 needlePositionOffset = Vector3.zero;

        public Vector3 GetProbeOffset() => probePositionOffset;
        public Vector3 GetNeedleOffset() => needlePositionOffset;
    }
}
