using UnityEngine;

namespace MedicalSimulator.UI
{
    public class ResultsUI : MonoBehaviour
    {
        [SerializeField] private GameObject resultsModal;

        public void DisplayScore(float score)
        {
            if (resultsModal != null) resultsModal.SetActive(true);
            Debug.Log($"[ResultsUI] Final Procedure Score: {score}/100");
        }
    }
}
