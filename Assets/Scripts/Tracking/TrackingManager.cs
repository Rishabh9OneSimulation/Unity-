using System;
using UnityEngine;

namespace MedicalSimulator.Tracking
{
    public class TrackingManager : MonoBehaviour
    {
        [Header("Dependencies")]
        [SerializeField] private UDPReceiver udpReceiver;
        [SerializeField] private CoordinateMapper coordinateMapper;

        [Tooltip("Follow the finger grip when supplied by Python. Disable to use the original palm position. Older senders continue to use the palm.")]
        [SerializeField] private bool useFingerGripPosition = true;

        public event Action<HandPose, Vector3, Quaternion> OnLeftHandUpdated;
        public event Action<HandPose, Vector3, Quaternion> OnRightHandUpdated;

        public PosePacketData CurrentPacket { get; private set; }
        public float LastPacketTime { get; private set; } = float.NegativeInfinity;
        public bool HasFreshPacket => Time.unscaledTime - LastPacketTime <= 0.3f;
        public string LeftGesture => CurrentPacket?.leftGesture ?? (CurrentPacket?.leftHand?.gesture ?? "none");
        public string RightGesture => CurrentPacket?.rightGesture ?? (CurrentPacket?.rightHand?.gesture ?? "none");
        public bool IsCalibrated => CurrentPacket?.isCalibrated ?? false;

        public bool UsesFingerGripPosition(HandPose pose) => useFingerGripPosition && pose?.gripPosition != null;

        private float lastLogTime = 0f;

        private void Awake()
        {
            if (udpReceiver == null) udpReceiver = GetComponent<UDPReceiver>();
            if (coordinateMapper == null) coordinateMapper = GetComponent<CoordinateMapper>();
        }

        private void Update()
        {
            if (udpReceiver == null) udpReceiver = GetComponent<UDPReceiver>();
            if (coordinateMapper == null) coordinateMapper = GetComponent<CoordinateMapper>();

            if (udpReceiver != null && udpReceiver.TryGetLatestPacket(out PosePacketData packet))
            {
                CurrentPacket = packet;
                LastPacketTime = Time.unscaledTime;
                ProcessHandData(packet);
            }
        }

        private void ProcessHandData(PosePacketData packet)
        {
            if (packet == null) return;

            // Process Left Hand (Probe)
            if (packet.leftHand != null && packet.leftHand.tracked)
            {
                Vector3 leftPos = MapHandPosition(packet.leftHand);
                Quaternion leftRot = coordinateMapper != null ? coordinateMapper.MapRotation(packet.leftHand.rotation) : Quaternion.identity;
                OnLeftHandUpdated?.Invoke(packet.leftHand, leftPos, leftRot);
            }

            // Process Right Hand (Needle)
            if (packet.rightHand != null && packet.rightHand.tracked)
            {
                Vector3 rightPos = MapHandPosition(packet.rightHand);
                Quaternion rightRot = coordinateMapper != null ? coordinateMapper.MapRotation(packet.rightHand.rotation) : Quaternion.identity;
                OnRightHandUpdated?.Invoke(packet.rightHand, rightPos, rightRot);
            }

            // Diagnostic Console Log once per second
            if (Time.time - lastLogTime > 1.0f)
            {
                lastLogTime = Time.time;
                bool hasLeft = packet.leftHand != null && packet.leftHand.tracked;
                bool hasRight = packet.rightHand != null && packet.rightHand.tracked;
                Debug.Log($"[TrackingManager Data Pipeline] UDP Port 5005 -> Left (Probe): [{(hasLeft ? LeftGesture.ToUpper() : "WAITING")}], Right (Needle): [{(hasRight ? RightGesture.ToUpper() : "WAITING")}], Calibrated: {IsCalibrated}");
            }
        }

        private Vector3 MapHandPosition(HandPose pose)
        {
            float[] position = UsesFingerGripPosition(pose)
                ? pose.gripPosition : pose.position;
            // HandAnchor already rejects nonfinite positions and pauses control.
            // A malformed grip must not suddenly relocate the tool to the palm.
            if (position == null || position.Length != 3 ||
                Array.Exists(position, value => float.IsNaN(value) || float.IsInfinity(value)))
                return new Vector3(float.NaN, float.NaN, float.NaN);
            return coordinateMapper != null ? coordinateMapper.MapPosition(position) : Vector3.zero;
        }
    }
}
