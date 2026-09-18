using UnityEngine;

namespace MedicalSimulator.Assessment
{
    public class ScoreCalculator : MonoBehaviour
    {
        [SerializeField] private ErrorTracker errorTracker;

        public float CalculateScore()
        {
            int penalties = errorTracker != null ? errorTracker.PenaltyPoints : 0;
            return Mathf.Max(0f, 100f - penalties);
        }
    }
}
