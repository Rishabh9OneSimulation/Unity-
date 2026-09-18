using UnityEngine;

namespace MedicalSimulator.Assessment
{
    public class AccuracyCalculator : MonoBehaviour
    {
        public float CalculateDistanceError(Vector3 targetPos, Vector3 needleTipPos)
        {
            return Vector3.Distance(targetPos, needleTipPos);
        }
    }
}