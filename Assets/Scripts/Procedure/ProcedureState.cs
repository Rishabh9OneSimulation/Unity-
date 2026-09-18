namespace MedicalSimulator.Procedure
{
    public enum ProcedureStep
    {
        WAITING_FOR_READY_POSE,
        CALIBRATING_WORKSPACE,
        PROBE_PLACEMENT,
        NEEDLE_INSERTION,
        TARGET_ACQUIRED,
        PROCEDURE_COMPLETE
    }
}
