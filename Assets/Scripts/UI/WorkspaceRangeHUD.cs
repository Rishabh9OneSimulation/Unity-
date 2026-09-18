using System;
using MedicalSimulator.Instruments;
using MedicalSimulator.Tracking;
using UnityEngine;

namespace MedicalSimulator.UI
{
    /// <summary>Advisory only: never changes a transform, grip, or movement mapping.</summary>
    [DefaultExecutionOrder(200)]
    public sealed class WorkspaceRangeHUD : MonoBehaviour
    {
        [Flags] public enum Edge { None = 0, Left = 1, Right = 2, Bottom = 4, Top = 8 }
        private TrackingManager tracking;
        private ProbeController probe;
        private NeedleController needle;
        private Camera view;
        private readonly Status left = new Status();
        private readonly Status right = new Status();
        private GUIStyle style;
        private float nextFind;

        private sealed class Status
        {
            public bool Seen;
            public string Direction = "";
            public string Message = "";
            public bool Urgent;
            public float ClearSince = float.NegativeInfinity;
            public Renderer[] Renderers;
            public Transform Tool;
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void Install()
        {
            if (FindAnyObjectByType<WorkspaceRangeHUD>() == null)
            {
                var hud = new GameObject("WorkspaceRangeHUD");
                hud.AddComponent<WorkspaceRangeHUD>();
                DontDestroyOnLoad(hud);
            }
        }

        // Unity viewport origin is bottom-left; webcam origin is top-left.
        public static Edge GetEdges(Rect bounds, float margin)
        {
            Edge edges = Edge.None;
            if (bounds.xMin < margin) edges |= Edge.Left;
            if (bounds.xMax > 1f - margin) edges |= Edge.Right;
            if (bounds.yMin < margin) edges |= Edge.Bottom;
            if (bounds.yMax > 1f - margin) edges |= Edge.Top;
            return edges;
        }

        public static string ReturnDirection(Edge edges, bool webcam)
        {
            string direction = "";
            if ((edges & (Edge.Left | Edge.Right)) == (Edge.Left | Edge.Right))
                direction = "Center your hand";
            else if ((edges & Edge.Left) != 0) direction = "Move your hand RIGHT";
            else if ((edges & Edge.Right) != 0) direction = "Move your hand LEFT";
            string vertical = "";
            if ((edges & (Edge.Top | Edge.Bottom)) == (Edge.Top | Edge.Bottom))
                vertical = webcam ? "move slightly farther from the webcam" : "return toward your calibrated working position";
            else if ((edges & Edge.Top) != 0)
                vertical = webcam ? "move FORWARD, away from you" : "LOWER your hand";
            else if ((edges & Edge.Bottom) != 0)
                vertical = webcam ? "move BACK toward you" : "LIFT your hand slightly";
            return direction + (direction.Length > 0 && vertical.Length > 0 ? "; " : "") + vertical;
        }

        public static bool ProjectBounds(Camera camera, Bounds bounds, out Rect rect)
        {
            Vector2 min = new Vector2(float.PositiveInfinity, float.PositiveInfinity);
            Vector2 max = new Vector2(float.NegativeInfinity, float.NegativeInfinity);
            for (int i = 0; i < 8; i++)
            {
                Vector3 corner = bounds.center + Vector3.Scale(bounds.extents,
                    new Vector3((i & 1) == 0 ? -1 : 1, (i & 2) == 0 ? -1 : 1, (i & 4) == 0 ? -1 : 1));
                Vector3 p = camera.WorldToViewportPoint(corner);
                if (p.z <= camera.nearClipPlane || p.z >= camera.farClipPlane ||
                    float.IsNaN(p.x) || float.IsNaN(p.y)) { rect = default; return false; }
                min = Vector2.Min(min, p); max = Vector2.Max(max, p);
            }
            rect = Rect.MinMaxRect(min.x, min.y, max.x, max.y);
            return true;
        }

        private void LateUpdate()
        {
            if (Time.unscaledTime >= nextFind)
            {
                if (tracking == null) tracking = FindAnyObjectByType<TrackingManager>();
                if (probe == null) probe = FindAnyObjectByType<ProbeController>();
                if (needle == null) needle = FindAnyObjectByType<NeedleController>();
                if (view == null) view = Camera.main;
                nextFind = Time.unscaledTime + 1f;
            }
            if (tracking == null) return;
            UpdateStatus(left, probe != null ? probe.transform : null, tracking.CurrentPacket?.leftHand);
            UpdateStatus(right, needle != null ? needle.transform : null, tracking.CurrentPacket?.rightHand);
        }

        private void UpdateStatus(Status state, Transform tool, HandPose pose)
        {
            if (tool == null) { state.Message = ""; return; }
            bool fresh = tracking.HasFreshPacket && pose != null && pose.tracked;
            if (!fresh)
            {
                if (state.Seen)
                {
                    state.Message = "TRACKING LOST — " + (state.Direction.Length > 0
                        ? "Last return direction: " + state.Direction
                        : "Bring your hand back into the webcam view at your calibrated working height");
                    state.Urgent = true;
                    state.ClearSince = float.NegativeInfinity;
                }
                return;
            }
            state.Seen = true;
            string direction = "", source = "";
            bool outside = false;
            var b = pose.imageBounds;
            if (b != null && b.Length == 4 && Array.TrueForAll(b, v => !float.IsNaN(v) && !float.IsInfinity(v)))
            {
                Rect cameraBounds = Rect.MinMaxRect(b[0], b[1], b[2], b[3]);
                Edge sensorEdges = GetEdges(cameraBounds, .06f);
                if (sensorEdges != Edge.None)
                {
                    direction = ReturnDirection(sensorEdges, true);
                    source = "WEBCAM EDGE";
                    outside = GetEdges(cameraBounds, 0f) != Edge.None;
                }
            }
            if (state.Tool != tool)
            {
                state.Tool = tool;
                state.Renderers = tool.GetComponentsInChildren<Renderer>();
            }
            if (view != null)
            {
                Bounds bounds = new Bounds(tool.position, Vector3.zero);
                bool hasRenderer = false;
                foreach (var renderer in state.Renderers)
                {
                    if (renderer == null || !renderer.enabled || !renderer.gameObject.activeInHierarchy) continue;
                    if (!hasRenderer) { bounds = renderer.bounds; hasRenderer = true; }
                    else bounds.Encapsulate(renderer.bounds);
                }
                bool projected = ProjectBounds(view, bounds, out Rect screenBounds);
                Edge screenEdges = projected ? GetEdges(screenBounds, .08f) : Edge.None;
                bool screenOutside = !projected || GetEdges(screenBounds, 0f) != Edge.None;
                if ((!projected || screenEdges != Edge.None) && (source.Length == 0 || screenOutside))
                {
                    direction = projected ? ReturnDirection(screenEdges, false) : "Return toward your calibrated working position";
                    source = "DISPLAY EDGE";
                    outside = screenOutside;
                }
            }
            if (source.Length > 0)
            {
                state.Direction = direction;
                state.Message = (outside ? "OUTSIDE " : "NEAR ") + source + " — " + direction;
                state.Urgent = outside;
                state.ClearSince = float.NegativeInfinity;
            }
            else
            {
                // Clear the remembered direction immediately once safely inside;
                // retain the banner briefly to avoid edge flicker.
                state.Direction = "";
                if (float.IsNegativeInfinity(state.ClearSince)) state.ClearSince = Time.unscaledTime;
                if (Time.unscaledTime - state.ClearSince >= .2f) state.Message = "";
            }
        }

        private void OnGUI()
        {
            if (style == null) style = new GUIStyle(GUI.skin.box) { fontSize = 18,
                wordWrap = true, alignment = TextAnchor.MiddleLeft, padding = new RectOffset(12, 12, 8, 8) };
            float width = Mathf.Max(1f, Mathf.Min(760f, Screen.width - 24f));
            float totalHeight = CardHeight("LEFT HAND / PROBE", left, width) +
                CardHeight("RIGHT HAND / NEEDLE", right, width);
            float y = Mathf.Max(12f, Screen.height - totalHeight - 12f);
            Draw("LEFT HAND / PROBE", left, width, ref y);
            Draw("RIGHT HAND / NEEDLE", right, width, ref y);
        }

        private void Draw(string label, Status state, float width, ref float y)
        {
            if (state.Message.Length == 0) return;
            Color previous = GUI.color;
            GUI.color = state.Urgent ? new Color(1f, .65f, .55f) : new Color(1f, .9f, .5f);
            string text = label + ": " + state.Message;
            float height = Mathf.Max(60f, style.CalcHeight(new GUIContent(text), width));
            GUI.Box(new Rect(12f, y, width, height), text, style);
            GUI.color = previous;
            y += height + 6f;
        }

        private float CardHeight(string label, Status state, float width)
        {
            return state.Message.Length == 0 ? 0f :
                Mathf.Max(60f, style.CalcHeight(new GUIContent(label + ": " + state.Message), width)) + 6f;
        }
    }
}
