using UnityEngine;

namespace MedicalSimulator.Assessment
{
    public class AssessmentManager : MonoBehaviour
    {
        [SerializeField] private ScoreCalculator scoreCalculator;
        [SerializeField] private ErrorTracker errorTracker;

        public float FinalScore => scoreCalculator != null ? scoreCalculator.CalculateScore() : 100f;
    }
}
