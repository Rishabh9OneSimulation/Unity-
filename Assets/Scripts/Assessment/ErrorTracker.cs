using UnityEngine;

namespace MedicalSimulator.Assessment
{
    public class ErrorTracker : MonoBehaviour
    {
        public int PenaltyPoints { get; private set; } = 0;

        public void RegisterPenalty(int points)
        {
            PenaltyPoints += points;
            Debug.Log($"[ErrorTracker] Penalty registered: +{points} pts. Total penalties: {PenaltyPoints}");
        }
    }
}
