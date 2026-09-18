using UnityEngine;

namespace MedicalSimulator.UI
{
    public class CalibrationUI : MonoBehaviour
    {
        [SerializeField] private GameObject calibrationPanel;

        public void ShowPanel(bool show)
        {
            if (calibrationPanel != null) calibrationPanel.SetActive(show);
        }
    }
}
