using System;
using UnityEngine;

namespace MedicalSimulator.Instruments
{
    /// <summary>Measures a hand-to-tool grip from a stable acquisition pose.</summary>
    [Serializable]
    public sealed class GripRotationCalibration
    {
        [Tooltip("Hold an allowed grip steady for this long before taking control.")]
        [Min(0f)] [SerializeField] private float stabilitySeconds = 0.25f;
        [Tooltip("Maximum rotation away from the first sample during grip acquisition, in degrees.")]
        [Range(0.1f, 45f)] [SerializeField] private float maxAngularDeviation = 6f;
        [Tooltip("Wait for hand smoothing to settle this close to the latest tracked rotation before capturing a grip.")]
        [Range(0.1f, 10f)] [SerializeField] private float maxSettlingAngle = 1.5f;
        [Tooltip("Number of distinct tracked poses required to acquire a grip.")]
        [Min(2)] [SerializeField] private int minimumSamples = 3;
        [Tooltip("Fresh tracked poses required to resume a saved grip after tracking loss or a gesture change.")]
        [Min(1)] [SerializeField] private int recoveryMinimumSamples = 2;
        [Tooltip("Blend back to the orientation given by the original calibration over this many seconds.")]
        [Min(0f)] [SerializeField] private float recoveryBlendSeconds = 0.2f;

        private Quaternion gripRotation = Quaternion.identity;
        private Quaternion candidateRotation;
        private float stableSince;
        private int stableSamples;
        private int lastPoseVersion;
        private bool hasPoseVersion;
        private int recoverySamples;
        private Quaternion recoveryStartRotation;
        private float recoveryStartedAt;

        public bool IsCalibrated { get; private set; }
        public bool IsAcquiring { get; private set; }
        public bool IsControlling { get; private set; }
        public bool IsRecovering { get; private set; }

        /// <summary>
        /// On first pickup the tool's current rotation is its authored scene pose.
        /// The measured grip persists for the session, including tracking loss and
        /// gesture changes. Only Reset explicitly discards the neutral reference.
        /// </summary>
        public bool TryGetRotation(Quaternion handRotation, Quaternion currentToolRotation,
            bool canControl, int poseVersion, float now, out Quaternion rotation,
            Quaternion? trackedRotation = null)
        {
            rotation = currentToolRotation;
            Quaternion sampleRotation = trackedRotation ?? handRotation;

            if (!canControl || !IsValidRotation(handRotation) || !IsValidRotation(sampleRotation) ||
                !IsValidRotation(currentToolRotation))
            {
                Pause();
                return false;
            }

            handRotation = handRotation.normalized;
            sampleRotation = sampleRotation.normalized;
            bool newSample = !hasPoseVersion || poseVersion != lastPoseVersion;
            lastPoseVersion = poseVersion;
            hasPoseVersion = true;

            if (IsCalibrated)
            {
                if (!IsControlling)
                {
                    // Pausing never changes gripRotation. Confirm live samples
                    // before moving a tool that was frozen during tracking loss.
                    if (!newSample) return false;
                    recoverySamples++;
                    if (recoverySamples < Mathf.Max(1, recoveryMinimumSamples))
                        return false;

                    recoveryStartRotation = currentToolRotation;
                    recoveryStartedAt = now;
                    IsControlling = true;
                    IsRecovering = true;
                }

                Quaternion targetRotation = (handRotation * gripRotation).normalized;
                if (IsRecovering)
                {
                    float blend = recoveryBlendSeconds <= 0f
                        ? 1f : Mathf.Clamp01((now - recoveryStartedAt) / recoveryBlendSeconds);
                    rotation = Quaternion.Slerp(recoveryStartRotation, targetRotation,
                        Mathf.SmoothStep(0f, 1f, blend));
                    if (blend >= 1f) IsRecovering = false;
                }
                else
                {
                    rotation = targetRotation;
                }
                return true;
            }

            // Check departure even between packets: interpolation can still move.
            if (IsAcquiring && Quaternion.Angle(candidateRotation, sampleRotation) > maxAngularDeviation)
            {
                IsAcquiring = false;
                stableSamples = 0;
            }

            // Repeated render frames carrying one packet cannot establish a grip.
            if (!newSample)
                return false;

            if (!IsAcquiring)
            {
                candidateRotation = sampleRotation;
                stableSince = now;
                stableSamples = 1;
                IsAcquiring = true;
            }
            else
            {
                stableSamples++;
            }

            if (stableSamples < Mathf.Max(2, minimumSamples) ||
                now - stableSince < Mathf.Max(0f, stabilitySeconds) ||
                Quaternion.Angle(handRotation, sampleRotation) > maxSettlingAngle)
                return false;

            gripRotation = (Quaternion.Inverse(handRotation) * currentToolRotation).normalized;
            IsCalibrated = true;
            IsAcquiring = false;
            IsControlling = true;
            // Keep the exact tool pose on the acquisition frame. Later frames follow
            // H(t) * inverse(H(reference)) * tool(reference), including compound tilts.
            return true;
        }

        /// <summary>Freeze control while retaining the saved neutral grip.</summary>
        public void Pause()
        {
            IsAcquiring = false;
            IsControlling = false;
            IsRecovering = false;
            stableSamples = 0;
            recoverySamples = 0;
        }

        /// <summary>Start a new calibration, only on explicit reset or a new session.</summary>
        public void Reset()
        {
            Pause();
            IsCalibrated = false;
            hasPoseVersion = false;
            gripRotation = Quaternion.identity;
        }

        public static bool IsValidRotation(float[] values)
        {
            return values != null && values.Length >= 4 &&
                IsValidRotation(new Quaternion(values[0], values[1], values[2], values[3]));
        }

        private static bool IsValidRotation(Quaternion value)
        {
            float magnitudeSquared = Quaternion.Dot(value, value);
            return !float.IsNaN(magnitudeSquared) && !float.IsInfinity(magnitudeSquared) &&
                magnitudeSquared > 0.000001f;
        }
    }
}
