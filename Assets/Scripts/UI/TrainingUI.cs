using UnityEngine;

namespace MedicalSimulator.UI
{
    public class TrainingUI : MonoBehaviour
    {
        [SerializeField] private GameObject trainingHUD;

        public void ToggleHUD(bool active)
        {
            if (trainingHUD != null) trainingHUD.SetActive(active);
        }
    }
}
