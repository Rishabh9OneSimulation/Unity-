using System.Diagnostics;
using System.IO;
using UnityEngine;

namespace MedicalSimulator.Core
{
    public class TrackingProcessManager : MonoBehaviour
    {
        private Process trackingProcess;

        private void Start()
        {
            LaunchPythonTrackingEngine();
        }

        private void LaunchPythonTrackingEngine()
        {
            string exePath = Path.Combine(Application.streamingAssetsPath, "tracking_engine.exe");
            if (File.Exists(exePath))
            {
                try
                {
                    trackingProcess = new Process();
                    trackingProcess.StartInfo.FileName = exePath;
                    trackingProcess.StartInfo.CreateNoWindow = true;
                    trackingProcess.StartInfo.UseShellExecute = false;
                    trackingProcess.Start();
                    UnityEngine.Debug.Log("[TrackingProcessManager] Launched background Python tracking engine.");
                }
                catch (System.Exception ex)
                {
                    UnityEngine.Debug.LogError($"[TrackingProcessManager] Failed to launch tracking engine: {ex.Message}");
                }
            }
        }

        private void OnApplicationQuit()
        {
            if (trackingProcess != null && !trackingProcess.HasExited)
            {
                try { trackingProcess.Kill(); } catch { }
                trackingProcess = null;
            }
        }
    }
}
