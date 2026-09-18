using UnityEngine;

namespace MedicalSimulator.Tracking
{ 
    public class CoordinateMapper : MonoBehaviour
    {
        [Header("Physical Camera Placement")]
        [Tooltip("Enable for a webcam below the hands: image up/down controls world Z, and distance from the webcam controls world Y.")]
        [SerializeField] private bool cameraBelowHands = true;

        [Header("Camera Viewport Mapping (1:1 Physical-to-Digital Camera)")]
        [Tooltip("Uses the Unity camera to size and center the workspace. Below-hand mode moves along world axes.")]
        [SerializeField] private bool matchCameraView = true;
        [SerializeField] private Camera targetCamera;
        [Tooltip("Distance from camera along forward axis where tools operate (default 6.0m hovering over phantom).")]
        [SerializeField] private float planeDistance = 6.0f;
        [Tooltip("Image horizontal/vertical sensitivity. With the webcam below, these control world X/Z.")]
        [SerializeField] private Vector2 viewportScale = new Vector2(1.0f, 1.0f);
        [Tooltip("Webcam distance sensitivity. Controls world Y with the webcam below, otherwise camera depth.")]
        [SerializeField] private float depthScale = 1.5f;
        [Tooltip("Raises the below-camera workspace in world Y without changing its width, depth, sensitivity, or rotation mapping.")]
        [SerializeField] private float workspaceHeightOffset = 0f;

        [Header("Legacy World Space Fallback")]
        [SerializeField] private Vector3 scaleFactors = new Vector3(1.5f, 1.5f, 1.5f);
        [SerializeField] private Vector3 positionOffset = new Vector3(0f, 0f, 0f);
        [Tooltip("Inverts the mapped forward/backward (Z) movement, including image vertical movement in below-hand mode.")]
        [SerializeField] private bool invertZ = false;

        private void Awake()
        {
            EnsureCamera();
        }

        private void EnsureCamera()
        {
            if (targetCamera == null)
            {
                targetCamera = Camera.main;
                if (targetCamera == null)
                    targetCamera = Object.FindAnyObjectByType<Camera>();
            }
        }

        public Vector3 MapPosition(float[] posArray)
        {
            if (posArray == null || posArray.Length < 3)
                return Vector3.zero;

            if (cameraBelowHands)
                return MapPositionFromBelow(posArray);

            float rawZ = invertZ ? -posArray[2] : posArray[2];

            if (matchCameraView)
            {
                EnsureCamera();

                if (targetCamera != null)
                {
                    // posArray[0] in [-1, +1] -> viewportX in [0, 1] (0 = left, 1 = right)
                    // posArray[1] in [-1, +1] -> viewportY in [0, 1] (0 = bottom, 1 = top)
                    float viewportX = 0.5f + (posArray[0] * 0.5f) * viewportScale.x;
                    float viewportY = 0.5f + (posArray[1] * 0.5f) * viewportScale.y;
                    float dist = planeDistance + (rawZ * depthScale);

                    return targetCamera.ViewportToWorldPoint(new Vector3(viewportX, viewportY, dist));
                }
            }

            // Fallback: Map camera coordinates to Unity 3D World space
            float x = posArray[0] * scaleFactors.x + positionOffset.x;
            float y = posArray[1] * scaleFactors.y + positionOffset.y;
            float z = rawZ * scaleFactors.z + positionOffset.z;

            return new Vector3(x, y, z);
        }

        private Vector3 MapPositionFromBelow(float[] posArray)
        {
            // The packet contains [image right, image up, distance away from webcam].
            // With the webcam looking up: lifting the hand increases packet Z,
            // and reaching forward increases packet Y. Keep the working X direction.
            float forward = invertZ ? -posArray[1] : posArray[1];

            if (matchCameraView)
            {
                EnsureCamera();
                if (targetCamera != null)
                {
                    // Measure the workspace at a fixed distance, then move in WORLD axes.
                    // Swapping inputs to ViewportToWorldPoint alone would still mix Y/Z
                    // when the Unity camera is tilted and change X as depth changes.
                    Vector3 center = targetCamera.ViewportToWorldPoint(new Vector3(0.5f, 0.5f, planeDistance));
                    Vector3 rightEdge = targetCamera.ViewportToWorldPoint(new Vector3(1f, 0.5f, planeDistance));
                    Vector3 topEdge = targetCamera.ViewportToWorldPoint(new Vector3(0.5f, 1f, planeDistance));
                    float halfWidth = Vector3.Distance(center, rightEdge);
                    float halfHeight = Vector3.Distance(center, topEdge);

                    return center + new Vector3(
                        posArray[0] * halfWidth * viewportScale.x,
                        posArray[2] * depthScale + workspaceHeightOffset,
                        forward * halfHeight * viewportScale.y);
                }
            }

            return new Vector3(
                posArray[0] * scaleFactors.x + positionOffset.x,
                posArray[2] * scaleFactors.y + positionOffset.y,
                forward * scaleFactors.z + positionOffset.z);
        }

        public Quaternion MapRotation(float[] rotArray)
        {
            if (rotArray == null || rotArray.Length < 4)
                return Quaternion.identity;

            // Quaternion [qx, qy, qz, qw]
            float qx = rotArray[0];
            float qy = rotArray[1];
            float qz = rotArray[2];
            float qw = rotArray[3];

            Quaternion raw = new Quaternion(qx, qy, qz, qw).normalized;

            return cameraBelowHands
                ? Quaternion.Euler(-90f, 0f, 0f) * raw
                : raw;
        }
    }
}
