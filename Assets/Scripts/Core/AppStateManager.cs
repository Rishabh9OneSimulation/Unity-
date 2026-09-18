using UnityEngine;

namespace MedicalSimulator.Core
{
    public class AppStateManager : MonoBehaviour
    {
        public enum AppState { BOOT, CALIBRATION, TRAINING, RESULTS }
        public AppState CurrentState { get; private set; } = AppState.BOOT;

        public void ChangeState(AppState newState)
        {
            CurrentState = newState;
            Debug.Log($"[AppStateManager] App State -> {CurrentState}");
        }
    }
}
