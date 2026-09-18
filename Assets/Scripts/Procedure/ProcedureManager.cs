using System;
using UnityEngine;

namespace MedicalSimulator.Procedure
{
    public class ProcedureManager : MonoBehaviour
    {
        public event Action<ProcedureStep> OnStepChanged;

        public ProcedureStep CurrentStep { get; private set; } = ProcedureStep.WAITING_FOR_READY_POSE;

        public void SetStep(ProcedureStep nextStep)
        {
            CurrentStep = nextStep;
            Debug.Log($"[ProcedureManager] Procedure Step -> {CurrentStep}");
            OnStepChanged?.Invoke(CurrentStep);
        }
    }
}
