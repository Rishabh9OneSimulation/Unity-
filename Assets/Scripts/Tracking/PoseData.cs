using System;

namespace MedicalSimulator.Tracking
{
    [Serializable]
    public class HandPose
    {
        public bool tracked;
        public float confidence;
        public float[] position = new float[3];
        // Optional finger-grip position. The original palm position remains available.
        public float[] gripPosition;
        public float[] rotation = new float[4];
        public string gesture;
        public bool ownsProbe;
        public bool ownsNeedle;
        // Normalized webcam bounds: left, top, right, bottom. Optional for older senders.
        public float[] imageBounds;
    }

    [Serializable]
    public class PosePacketData
    {
        public string leftGesture;
        public string rightGesture;
        public bool isCalibrated;
        public float timestamp;
        public HandPose leftHand;
        public HandPose rightHand;
    }
}
