using System;
using MedicalSimulator.Instruments;
using MedicalSimulator.Tracking;
using UnityEngine;

namespace MedicalSimulator.UI
{
    /// <summary>
    /// Screen-Space Telemetry HUD Card for Real-Time Needle Angle & Procedural Feedback.
    /// Displays insertion angle relative to the horizontal patient/phantom skin surface,
    /// 3D orientation (Pitch/Roll), grip state, and target angle guidance.
    /// Automatically renders in both Unity Editor and standalone .exe builds.
    /// </summary>
    public class NeedleTelemetryHUD : MonoBehaviour
    {
        public enum NeedleAxis
        {
            Auto = 0,
            LeftX = 1,       // -X (needle.fbx shaft pointing towards sharp tip)
            RightX = 2,      // +X
            UpY = 3,         // +Y
            DownY = 4,       // -Y
            ForwardZ = 5,    // +Z
            BackwardZ = 6    // -Z
        }

        public enum ScreenCorner
        {
            TopRight,
            TopLeft,
            BottomRight,
            BottomLeft
        }

        [Header("References (Auto-detected if null)")]
        [SerializeField] private NeedleController needleController;
        [SerializeField] private TrackingManager trackingManager;
        [Tooltip("Optional phantom transform. If null, world horizontal plane (Vector3.up) is used.")]
        [SerializeField] private Transform phantomSurface;

        [Header("Telemetry Configuration")]
        [Tooltip("Local axis representing the needle shaft pointing towards the tip. Auto detects mesh bounds.")]
        [SerializeField] private NeedleAxis needleShaftAxis = NeedleAxis.Auto;

        [Tooltip("Target procedure insertion angle range (in degrees).")]
        [SerializeField] private Vector2 targetAngleRange = new Vector2(30f, 45f);

        [Tooltip("Screen placement corner for the HUD card.")]
        [SerializeField] private ScreenCorner cardPosition = ScreenCorner.TopRight;

        [Header("Card Visibility & Controls")]
        [SerializeField] private bool showHUD = true;
        [Tooltip("Key to toggle HUD visibility on/off.")]
        [SerializeField] private KeyCode toggleKey = KeyCode.H;

        // Current real-time metrics
        public float InsertionAngle { get; private set; }
        public float PitchAngle { get; private set; }
        public float RollAngle { get; private set; }
        public string ActiveGesture { get; private set; } = "NONE";
        public bool IsTargetAngleMet { get; private set; }

        private NeedleAxis resolvedAxis = NeedleAxis.Auto;

        // GUI Styles and Textures (Cached for 0 GC Allocation)
        private GUIStyle cardStyle;
        private GUIStyle titleStyle;
        private GUIStyle largeAngleStyle;
        private GUIStyle labelStyle;
        private GUIStyle valueStyle;
        private GUIStyle statusBadgeStyle;
        private Texture2D cardBackgroundTex;
        private Texture2D badgeTex;
        private bool stylesInitialized;

        /// <summary>
        /// Automatically ensures the Needle Telemetry HUD is present and running in any scene or standalone .exe build.
        /// </summary>
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void AutoInitializeHUD()
        {
            if (UnityEngine.Object.FindAnyObjectByType<NeedleTelemetryHUD>() == null)
            {
                GameObject hudGO = new GameObject("NeedleTelemetryHUD");
                hudGO.AddComponent<NeedleTelemetryHUD>();
                UnityEngine.Object.DontDestroyOnLoad(hudGO);
                Debug.Log("[NeedleTelemetryHUD] Real-Time Needle Telemetry HUD initialized automatically.");
            }
        }

        private void Awake()
        {
            FindReferences();
        }

        private void Start()
        {
            FindReferences();
        }

        private void Update()
        {
            HandleToggleInput();

            if (needleController == null || trackingManager == null)
            {
                FindReferences();
            }

            CalculateTelemetry();
        }

        private void HandleToggleInput()
        {
            try
            {
#if ENABLE_INPUT_SYSTEM
                if (UnityEngine.InputSystem.Keyboard.current != null && UnityEngine.InputSystem.Keyboard.current.hKey.wasPressedThisFrame)
                {
                    showHUD = !showHUD;
                }
#elif ENABLE_LEGACY_INPUT_MANAGER
                if (Input.GetKeyDown(toggleKey))
                {
                    showHUD = !showHUD;
                }
#endif
            }
            catch (Exception)
            {
                // Never let toggle input crash the telemetry pipeline
            }
        }

        private void FindReferences()
        {
            if (needleController == null)
            {
                needleController = UnityEngine.Object.FindAnyObjectByType<NeedleController>();
                if (needleController == null)
                {
                    var needleGO = GameObject.Find("needle") ?? GameObject.Find("Needle");
                    if (needleGO != null) needleController = needleGO.GetComponentInChildren<NeedleController>(true);
                }
            }

            if (trackingManager == null)
                trackingManager = UnityEngine.Object.FindAnyObjectByType<TrackingManager>();

            if (phantomSurface == null)
            {
                var phantom = GameObject.Find("Phantom") ?? GameObject.Find("phantom") ?? GameObject.Find("phantombody");
                if (phantom != null) phantomSurface = phantom.transform;
            }
        }

        private Vector3 GetNeedleDirection()
        {
            Transform nTransform = needleController != null ? needleController.transform : null;
            if (nTransform == null)
            {
                var needleGO = GameObject.Find("needle") ?? GameObject.Find("Needle");
                if (needleGO != null) nTransform = needleGO.transform;
            }
            if (nTransform == null) return -Vector3.up;

            // 1. If NeedleTip is assigned and separated from transform origin, compute vector
            if (needleController != null && needleController.NeedleTip != null && needleController.NeedleTip != nTransform)
            {
                Vector3 tipDir = needleController.NeedleTip.position - nTransform.position;
                if (tipDir.sqrMagnitude > 0.0001f)
                    return tipDir.normalized;
            }

            // 2. If user explicitly chose an axis other than Auto, use that axis
            if (needleShaftAxis != NeedleAxis.Auto)
            {
                return GetExplicitDirection(nTransform, needleShaftAxis);
            }

            // 3. Auto-detect from MeshFilter geometry (cached)
            if (resolvedAxis == NeedleAxis.Auto)
            {
                var mf = nTransform.GetComponentInChildren<MeshFilter>();
                if (mf != null && mf.sharedMesh != null)
                {
                    Vector3 size = mf.sharedMesh.bounds.size;
                    Vector3 min = mf.sharedMesh.bounds.min;
                    Vector3 max = mf.sharedMesh.bounds.max;

                    // Detect which axis has the elongated needle shaft (span ~200 units)
                    if (size.x >= size.y && size.x >= size.z)
                    {
                        // Needle tip is further away from model origin
                        resolvedAxis = Mathf.Abs(min.x) > Mathf.Abs(max.x) ? NeedleAxis.LeftX : NeedleAxis.RightX;
                    }
                    else if (size.y >= size.x && size.y >= size.z)
                    {
                        resolvedAxis = Mathf.Abs(min.y) > Mathf.Abs(max.y) ? NeedleAxis.DownY : NeedleAxis.UpY;
                    }
                    else
                    {
                        resolvedAxis = Mathf.Abs(min.z) > Mathf.Abs(max.z) ? NeedleAxis.BackwardZ : NeedleAxis.ForwardZ;
                    }
                }
                else
                {
                    // Default fallback for needle.fbx (shaft extends along -X)
                    resolvedAxis = NeedleAxis.LeftX;
                }
            }

            return GetExplicitDirection(nTransform, resolvedAxis);
        }

        private Vector3 GetExplicitDirection(Transform t, NeedleAxis axis)
        {
            switch (axis)
            {
                case NeedleAxis.LeftX:     return -t.right;
                case NeedleAxis.RightX:    return t.right;
                case NeedleAxis.UpY:       return t.up;
                case NeedleAxis.DownY:     return -t.up;
                case NeedleAxis.ForwardZ:  return t.forward;
                case NeedleAxis.BackwardZ: return -t.forward;
                default:                   return -t.right;
            }
        }

        private void CalculateTelemetry()
        {
            try
            {
                Vector3 needleDir = GetNeedleDirection();
                Vector3 surfaceNormal = phantomSurface != null ? phantomSurface.up : Vector3.up;

                // Skin Surface Insertion Angle (0° = flat on skin, 90° = vertical / perpendicular)
                // dot = sine of angle between needle trajectory and horizontal plane
                float dot = Mathf.Clamp(Vector3.Dot(needleDir, surfaceNormal), -1f, 1f);
                InsertionAngle = Mathf.Asin(Mathf.Abs(dot)) * Mathf.Rad2Deg;

                // Check clinical target window
                IsTargetAngleMet = (InsertionAngle >= targetAngleRange.x && InsertionAngle <= targetAngleRange.y);

                // Procedural Needle Elevation (Pitch) and Compass Azimuth (Heading)
                // Pitch: elevation angle relative to horizontal plane (-90° to +90°)
                PitchAngle = Mathf.Asin(Mathf.Clamp(needleDir.y, -1f, 1f)) * Mathf.Rad2Deg;

                // Heading: azimuth compass direction on horizontal ground plane (-180° to +180°)
                RollAngle = Mathf.Atan2(needleDir.x, needleDir.z) * Mathf.Rad2Deg;

                // Gesture reading from Tracking Pipeline
                string raw = trackingManager != null ? trackingManager.RightGesture : "none";
                ActiveGesture = (raw ?? "none").ToUpperInvariant();
            }
            catch (Exception ex)
            {
                Debug.LogWarning($"[NeedleTelemetryHUD] Calculation exception: {ex.Message}");
            }
        }

        private void InitStyles()
        {
            if (stylesInitialized && cardStyle != null) return;

            // Semi-transparent dark slate background texture
            cardBackgroundTex = new Texture2D(1, 1);
            cardBackgroundTex.SetPixel(0, 0, new Color(0.06f, 0.09f, 0.16f, 0.90f)); // #101828 @ 90%
            cardBackgroundTex.Apply();

            badgeTex = new Texture2D(1, 1);
            badgeTex.SetPixel(0, 0, new Color(0.12f, 0.18f, 0.28f, 0.95f));
            badgeTex.Apply();

            cardStyle = new GUIStyle(GUI.skin.box)
            {
                normal = { background = cardBackgroundTex }
            };

            titleStyle = new GUIStyle(GUI.skin.label)
            {
                fontSize = 12,
                fontStyle = FontStyle.Bold,
                alignment = TextAnchor.MiddleLeft
            };
            titleStyle.normal.textColor = new Color(0.60f, 0.68f, 0.78f);

            largeAngleStyle = new GUIStyle(GUI.skin.label)
            {
                fontSize = 32,
                fontStyle = FontStyle.Bold,
                alignment = TextAnchor.MiddleLeft
            };

            labelStyle = new GUIStyle(GUI.skin.label)
            {
                fontSize = 11,
                fontStyle = FontStyle.Normal,
                alignment = TextAnchor.MiddleLeft
            };
            labelStyle.normal.textColor = new Color(0.58f, 0.64f, 0.72f);

            valueStyle = new GUIStyle(GUI.skin.label)
            {
                fontSize = 12,
                fontStyle = FontStyle.Bold,
                alignment = TextAnchor.MiddleRight
            };
            valueStyle.normal.textColor = Color.white;

            statusBadgeStyle = new GUIStyle(GUI.skin.box)
            {
                normal = { background = badgeTex },
                fontSize = 11,
                fontStyle = FontStyle.Bold,
                alignment = TextAnchor.MiddleCenter
            };

            stylesInitialized = true;
        }

        private void OnGUI()
        {
            if (!showHUD) return;

            InitStyles();
            GUI.depth = -100;

            const float cardWidth = 280f;
            const float cardHeight = 178f;
            const float margin = 20f;

            float x;
            float y;

            switch (cardPosition)
            {
                case ScreenCorner.TopRight:
                    x = Screen.width - cardWidth - margin;
                    y = margin;
                    break;
                case ScreenCorner.TopLeft:
                    x = margin;
                    y = margin;
                    break;
                case ScreenCorner.BottomRight:
                    x = Screen.width - cardWidth - margin;
                    y = Screen.height - cardHeight - margin;
                    break;
                case ScreenCorner.BottomLeft:
                    x = margin;
                    y = Screen.height - cardHeight - margin;
                    break;
                default:
                    x = Screen.width - cardWidth - margin;
                    y = margin;
                    break;
            }

            Rect cardRect = new Rect(x, y, cardWidth, cardHeight);

            // 1. Draw Card Background Box
            GUI.Box(cardRect, GUIContent.none, cardStyle);

            float padX = x + 16f;
            float padY = y + 12f;
            float contentWidth = cardWidth - 32f;

            // 2. Header Row: Title & Toggle Hint
            string dot = ActiveGesture != "NONE" && ActiveGesture != "OPEN" ? "● " : "○ ";
            GUI.Label(new Rect(padX, padY, contentWidth - 70f, 20f), dot + "NEEDLE TELEMETRY", titleStyle);
            GUI.Label(new Rect(padX + contentWidth - 65f, padY, 65f, 20f), "[H] Toggle", labelStyle);

            // 3. Main Metric Row: Insertion Angle & Target Badge
            Color angleColor = IsTargetAngleMet ? new Color(0.15f, 0.90f, 0.45f) : new Color(0.35f, 0.75f, 1.0f);
            largeAngleStyle.normal.textColor = angleColor;
            GUI.Label(new Rect(padX, padY + 24f, 130f, 40f), $"{InsertionAngle:0.0}°", largeAngleStyle);

            string targetText = IsTargetAngleMet ? "TARGET OK" : $"{targetAngleRange.x:0}°-{targetAngleRange.y:0}°";
            statusBadgeStyle.normal.textColor = IsTargetAngleMet ? new Color(0.2f, 0.9f, 0.4f) : new Color(0.95f, 0.75f, 0.2f);
            GUI.Label(new Rect(padX + contentWidth - 95f, padY + 30f, 95f, 24f), targetText, statusBadgeStyle);

            // 4. Subtitle
            GUI.Label(new Rect(padX, padY + 66f, contentWidth, 18f), "Surface Insertion Angle (0° Flat — 90° Vert)", labelStyle);

            // 5. Grid Row 1: Pitch / Roll
            GUI.Label(new Rect(padX, padY + 92f, 100f, 20f), "Pitch / Roll:", labelStyle);
            valueStyle.normal.textColor = Color.white;
            GUI.Label(new Rect(padX + 100f, padY + 92f, contentWidth - 100f, 20f), $"{PitchAngle:0}° / {RollAngle:0}°", valueStyle);

            // 6. Grid Row 2: Grip Status
            GUI.Label(new Rect(padX, padY + 116f, 100f, 20f), "Grip Status:", labelStyle);
            Color gripColor = ActiveGesture switch
            {
                "PINCH" => new Color(0.2f, 0.9f, 0.4f), // Green
                "GRAB"  => new Color(0.3f, 0.8f, 1.0f), // Cyan
                "OPEN"  => new Color(1.0f, 0.6f, 0.2f), // Orange
                _       => new Color(0.6f, 0.6f, 0.6f)  // Gray
            };
            valueStyle.normal.textColor = gripColor;
            GUI.Label(new Rect(padX + 100f, padY + 116f, contentWidth - 100f, 20f), $"[{ActiveGesture}]", valueStyle);
            valueStyle.normal.textColor = Color.white;
            string calibrationHint = needleController == null ? "Waiting for needle" :
                needleController.NeedsPinchCalibration ?
                    (needleController.IsAcquiringGrip ? "Hold pinch steady..." : "Start with a steady three-finger pinch") :
                needleController.IsGripCalibrated ?
                    (needleController.IsGripControlActive ? "Grip calibrated" : "Tracking paused - grip saved") : "Manual grip alignment";
            GUI.Label(new Rect(padX, padY + 140f, contentWidth, 20f), calibrationHint, labelStyle);
        }

        private void OnDestroy()
        {
            if (cardBackgroundTex != null) Destroy(cardBackgroundTex);
            if (badgeTex != null) Destroy(badgeTex);
        }
    }
}
