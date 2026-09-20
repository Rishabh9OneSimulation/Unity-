using System;
using System.Reflection;
using MedicalSimulator.Hands;
using MedicalSimulator.Instruments;
using MedicalSimulator.Tracking;
using MedicalSimulator.UI;
using UnityEditor;
using UnityEngine;

// Run in an isolated Unity project using Run-Validation.ps1. No camera or UDP required.
public static class GripCalibrationChecks
{
    private static int assertions;

    public static void Run()
    {
        try
        {
            CheckInitialCalibration();
            CheckPersistentRecovery();
            CheckResetAndIndependence();
            CheckWorkspaceHeight();
            CheckWorkspaceWarnings();
            CheckFingerGripMapping();
            CheckController(typeof(ProbeController), true);
            CheckController(typeof(NeedleController), false);
            Debug.Log("GRIP_PERSISTENCE_PASSED assertions=" + assertions);
            EditorApplication.Exit(0);
        }
        catch (Exception error)
        {
            Debug.LogError("GRIP_PERSISTENCE_FAILED after " + assertions + " assertions\n" + error);
            EditorApplication.Exit(1);
        }
    }

    private static void CheckInitialCalibration()
    {
        var grip = new GripRotationCalibration();
        Quaternion hand = Quaternion.Euler(24f, -51f, 18f);
        Quaternion tool = Quaternion.Euler(-130f, 12.33f, 66.039f);
        Require(!grip.TryGetRotation(hand, tool, true, 1, 0f, out _), "initial sample must wait");
        Require(!grip.TryGetRotation(hand, tool, true, 1, 10f, out _), "one stale sample cannot calibrate");
        grip.Reset();
        Require(!grip.TryGetRotation(hand, tool, true, 1, 0f, out _), "dwell start");
        Require(!grip.TryGetRotation(hand, tool, true, 2, 0.1f, out _), "dwell not elapsed");
        Require(!grip.TryGetRotation(hand, tool, true, 3, 0.2f, out _), "three poses still require dwell");
        Require(grip.TryGetRotation(hand, tool, true, 4, 0.3f, out Quaternion acquired), "stable neutral calibration");
        SameRotation(acquired, tool, "scene orientation on first acquisition");
        Require(grip.IsCalibrated && grip.IsControlling && !grip.IsAcquiring, "calibrated and active are separate states");

        foreach (Vector3 axis in new[] { Vector3.right, Vector3.up, Vector3.forward, new Vector3(1f, 2f, 3f).normalized })
        {
            foreach (float degrees in new[] { -65f, 65f })
            {
                Quaternion delta = Quaternion.AngleAxis(degrees, axis);
                Require(grip.TryGetRotation(delta * hand, acquired, true, 5, 0.5f, out Quaternion moved), "follow wrist");
                SameRotation(moved, delta * tool, "world wrist axis preserved from compound reference");
            }
        }

        var moving = new GripRotationCalibration();
        moving.TryGetRotation(hand, tool, true, 1, 0f, out _);
        Quaternion turned = Quaternion.AngleAxis(20f, Vector3.up) * hand;
        Require(!moving.TryGetRotation(turned, tool, true, 2, 0.3f, out _), "moving hand restarts initial dwell");
        Require(!moving.TryGetRotation(turned, tool, false, 3, 0.4f, out _), "loss cancels unfinished acquisition");
        Require(!moving.IsCalibrated && !moving.IsAcquiring, "incomplete reference is not retained as calibration");

        var lagging = new GripRotationCalibration();
        lagging.TryGetRotation(hand, tool, true, 1, 0f, out _, turned);
        lagging.TryGetRotation(hand, tool, true, 2, 0.15f, out _, turned);
        Require(!lagging.TryGetRotation(hand, tool, true, 3, 0.3f, out _, turned), "smoothing must settle before initial capture");
        Require(lagging.TryGetRotation(turned, tool, true, 4, 0.4f, out _, turned), "settled initial capture");
        Debug.Log("PASS initial neutral calibration and wrist axes");
    }

    private static GripRotationCalibration Calibrate(Quaternion hand, Quaternion tool)
    {
        var grip = new GripRotationCalibration();
        grip.TryGetRotation(hand, tool, true, 1, 0f, out _);
        grip.TryGetRotation(hand, tool, true, 2, 0.15f, out _);
        Require(grip.TryGetRotation(hand, tool, true, 3, 0.3f, out _), "calibration setup");
        return grip;
    }

    private static void CheckPersistentRecovery()
    {
        Quaternion neutralHand = Quaternion.Euler(24f, -51f, 18f);
        Quaternion neutralTool = Quaternion.Euler(-40f, -100f, -100f);
        var grip = Calibrate(neutralHand, neutralTool);
        Quaternion originalGrip = Get<Quaternion>(grip, "gripRotation");
        Quaternion displayed = neutralTool;
        int version = 4;

        for (int cycle = 0; cycle < 30; cycle++)
        {
            float time = 1f + cycle * 20f;
            Quaternion delta = Quaternion.Euler(25f + cycle, -53f, 70f - cycle);
            Require(grip.TryGetRotation(delta * neutralHand, displayed, true, version++, time, out displayed), "rotate before loss");
            SameRotation(displayed, delta * neutralTool, "pre-loss rotation");
            Quaternion frozen = displayed;

            Require(!grip.TryGetRotation(neutralHand, displayed, false, version, time + 0.1f, out displayed), "freeze immediately");
            Require(!grip.TryGetRotation(neutralHand, displayed, false, version, time + 8f, out displayed), "long dropout remains paused");
            Require(grip.IsCalibrated && !grip.IsControlling, "long dropout preserves neutral reference");
            SameRotation(displayed, frozen, "frozen pose during loss");
            SameRotation(Get<Quaternion>(grip, "gripRotation"), originalGrip, "saved offset unchanged during loss");

            int firstReturn = version++;
            Require(!grip.TryGetRotation(neutralHand, displayed, true, firstReturn, time + 9f, out displayed), "require multiple fresh recovery poses");
            Require(!grip.TryGetRotation(neutralHand, displayed, true, firstReturn, time + 9.02f, out displayed), "duplicate recovery frame is not a new pose");
            Require(grip.TryGetRotation(neutralHand, displayed, true, version++, time + 9.05f, out displayed), "start recovery using saved grip");
            Require(grip.IsRecovering && grip.IsControlling, "recovery active");
            SameRotation(displayed, frozen, "recovery starts without a snap");
            Require(grip.TryGetRotation(neutralHand, displayed, true, version++, time + 9.15f, out displayed), "recovery midpoint");
            float error = Quaternion.Angle(displayed, neutralTool);
            Require(error > 0.1f && error < Quaternion.Angle(frozen, neutralTool), "blend moves toward original neutral");
            Require(grip.TryGetRotation(neutralHand, displayed, true, version++, time + 9.31f, out displayed), "recovery completes");
            Require(!grip.IsRecovering, "blend has a finite completion");
            SameRotation(displayed, neutralTool, "return to original neutral without accumulated offset");
            SameRotation(Get<Quaternion>(grip, "gripRotation"), originalGrip, "recovery never rewrites saved grip");
        }

        Quaternion invalid = new Quaternion(float.NaN, 0f, 0f, 1f);
        Require(!grip.TryGetRotation(invalid, displayed, true, version++, 700f, out _), "invalid rotation pauses");
        Require(grip.IsCalibrated && !grip.IsControlling, "invalid rotation retains calibration");
        grip.TryGetRotation(neutralHand, displayed, true, version++, 701f, out _);
        grip.TryGetRotation(neutralHand, displayed, true, version++, 701.02f, out displayed);
        Quaternion changedHand = Quaternion.Euler(45f, 12f, -28f) * neutralHand;
        Require(grip.TryGetRotation(changedHand, displayed, true, version++, 701.3f, out displayed), "moving target during recovery");
        SameRotation(displayed, Quaternion.Euler(45f, 12f, -28f) * neutralTool, "recovery follows current hand, not a frozen target");

        grip.Pause();
        Set(grip, "recoveryBlendSeconds", 0f);
        grip.TryGetRotation(neutralHand, displayed, true, version++, 702f, out _);
        Require(grip.TryGetRotation(neutralHand, displayed, true, version++, 702.02f, out displayed), "zero-duration recovery is supported");
        SameRotation(displayed, neutralTool, "zero-duration recovery retains neutral mapping");
        Debug.Log("PASS 30 repeated loss/recovery cycles, invalid samples and moving recovery target");
    }

    private static void CheckResetAndIndependence()
    {
        Quaternion leftHand = Quaternion.Euler(11f, 48f, -30f);
        Quaternion rightHand = Quaternion.Euler(-23f, -52f, 18f);
        Quaternion leftTool = Quaternion.Euler(-130f, 12f, 66f);
        Quaternion rightTool = Quaternion.Euler(-40f, -100f, -100f);
        var left = Calibrate(leftHand, leftTool);
        var right = Calibrate(rightHand, rightTool);
        Quaternion rightGrip = Get<Quaternion>(right, "gripRotation");
        left.Pause();
        Require(left.IsCalibrated && !left.IsControlling, "pause preserves left calibration");
        Require(right.IsCalibrated && right.IsControlling, "left pause does not affect right");
        left.Reset();
        Require(!left.IsCalibrated && !left.IsControlling, "explicit reset clears selected calibration");
        Require(right.IsCalibrated, "explicit left reset leaves right calibrated");
        SameRotation(Get<Quaternion>(right, "gripRotation"), rightGrip, "independent saved grips");
        Quaternion replacementHand = Quaternion.Euler(70f, 20f, 40f);
        left.TryGetRotation(replacementHand, leftTool, true, 5, 1f, out _);
        left.TryGetRotation(replacementHand, leftTool, true, 6, 1.15f, out _);
        Require(left.TryGetRotation(replacementHand, leftTool, true, 7, 1.3f, out Quaternion result), "explicit reset allows new deliberate calibration");
        SameRotation(result, leftTool, "new reference retains desired tool pose");
        Debug.Log("PASS independent instruments and explicit reset");
    }

    private static void CheckController(Type controllerType, bool left)
    {
        var trackingObject = new GameObject("Validation tracking");
        var tracking = trackingObject.AddComponent<TrackingManager>();
        var anchorObject = new GameObject("Validation anchor");
        var anchor = anchorObject.AddComponent<HandAnchor>();
        Invoke(anchor, "Awake");
        var toolObject = new GameObject(controllerType.Name);
        Quaternion neutralHand = left ? Quaternion.Euler(18f, 47f, -31f) : Quaternion.Euler(-20f, -51f, 29f);
        Quaternion neutralTool = left ? Quaternion.Euler(-130f, 12f, 66f) : Quaternion.Euler(-40f, -100f, -100f);
        toolObject.transform.rotation = neutralTool;
        toolObject.transform.localScale = new Vector3(0.7f, 5f, 5f);
        var controller = (MonoBehaviour)toolObject.AddComponent(controllerType);
        Invoke(controller, "Awake");
        Set(controller, left ? "leftHandAnchor" : "rightHandAnchor", anchor);
        Set(controller, "trackingManager", tracking);
        var grip = Get<GripRotationCalibration>(controller, "gripCalibration");
        // Controller integration uses actual Unity components; time-dependent behavior
        // is tested with production durations in CheckPersistentRecovery above.
        Set(grip, "stabilitySeconds", 0f);
        Vector3 offset = new Vector3(0.03f, -0.02f, 0.01f);
        Set(controller, "positionOffset", offset);
        Vector3 position = new Vector3(1.2f, 3.4f, -2.5f);
        bool fingerAttachment = false;

        Action<Quaternion, string> feed = (handRotation, gesture) =>
        {
            var pose = new HandPose { tracked = true, rotation = Array(handRotation), gesture = gesture };
            if (fingerAttachment) pose.gripPosition = new[] { 0f, 0f, 0f };
            var packet = new PosePacketData();
            if (left) { packet.leftHand = pose; packet.leftGesture = gesture; }
            else { packet.rightHand = pose; packet.rightGesture = gesture; }
            Set(tracking, "<CurrentPacket>k__BackingField", packet);
            anchor.UpdatePose(position, handRotation, true);
            anchor.transform.position = position;
            anchor.transform.rotation = handRotation;
            Invoke(controller, "LateUpdate");
        };

        if (!left)
        {
            for (int i = 0; i < 5; i++) feed(Quaternion.Euler(80f, 20f, -30f), "grab");
            Require(!grip.IsCalibrated, "needle fist must not capture precision neutral");
            SameRotation(toolObject.transform.rotation, neutralTool, "needle waits in authored scene pose for pinch");
        }
        feed(neutralHand, "pinch");
        feed(neutralHand, "pinch");
        feed(neutralHand, "pinch");
        Require(grip.IsCalibrated && grip.IsControlling, controllerType.Name + " initial calibration");
        SameRotation(toolObject.transform.rotation, neutralTool, "controller scene orientation");
        Quaternion savedGrip = Get<Quaternion>(grip, "gripRotation");

        // Screen visibility must never define a new grip reference. Moving to
        // extreme positions and back with the same hand rotation keeps the pose.
        Vector3 workingPosition = position;
        Quaternion heldHand = Quaternion.Euler(35f, -20f, 17f) * neutralHand;
        feed(heldHand, "pinch");
        Quaternion heldTool = toolObject.transform.rotation;
        foreach (var displaced in new[] { Vector3.up * 100f, Vector3.left * 100f,
            Vector3.right * 100f, Vector3.forward * 100f, Vector3.back * 100f })
        {
            position = displaced;
            feed(heldHand, "pinch");
            SameRotation(toolObject.transform.rotation, heldTool, "off-screen translation retains orientation");
            position = workingPosition;
            feed(heldHand, "pinch");
            SameRotation(toolObject.transform.rotation, heldTool, "same-pose return retains exact orientation");
            SameRotation(Get<Quaternion>(grip, "gripRotation"), savedGrip, "screen exit cannot recapture calibration");
        }

        for (int cycle = 0; cycle < 16; cycle++)
        {
            Quaternion tiltedHand = Quaternion.Euler(30f + cycle, -40f, 65f) * neutralHand;
            feed(tiltedHand, cycle % 2 == 0 ? "grab" : "pinch");
            SameRotation(toolObject.transform.rotation, Quaternion.Euler(30f + cycle, -40f, 65f) * neutralTool,
                "allowed gesture changes keep mapping");
            Quaternion frozen = toolObject.transform.rotation;

            switch (cycle % 4)
            {
                case 0: // Hand outside camera range / packet omits the hand.
                    Set(tracking, "<CurrentPacket>k__BackingField", new PosePacketData());
                    Invoke(controller, "LateUpdate");
                    break;
                case 1: // Stopped packet stream despite a last tracked gesture.
                    Set(anchor, "lastPoseTime", Time.unscaledTime - 5f);
                    Invoke(controller, "LateUpdate");
                    break;
                case 2:
                    feed(neutralHand, "open");
                    break;
                case 3:
                    controller.enabled = false;
                    Invoke(controller, "OnDisable");
                    controller.enabled = true;
                    Invoke(controller, "OnEnable");
                    break;
            }
            Require(grip.IsCalibrated && !grip.IsControlling, "controller interruption preserves reference");
            SameRotation(toolObject.transform.rotation, frozen, "controller freezes on interruption");
            feed(neutralHand, "pinch");
            SameRotation(toolObject.transform.rotation, frozen, "one fresh recovery pose still freezes");
            feed(neutralHand, "pinch");
            SameRotation(toolObject.transform.rotation, frozen, "controller recovery begins without snapping");
            Require(grip.IsRecovering, "controller recovery uses smoothing");
            Set(grip, "recoveryStartedAt", Time.unscaledTime - 0.3f);
            feed(neutralHand, "pinch");
            SameRotation(toolObject.transform.rotation, neutralTool, "controller returns to original neutral each cycle");
            SameRotation(Get<Quaternion>(grip, "gripRotation"), savedGrip, "controller never rewrites reference");
            Require(Vector3.Distance(toolObject.transform.position,
                position + toolObject.transform.rotation * offset) < 0.00002f, "position mapping formula preserved");
        }

        var invalidPose = new HandPose { tracked = true, rotation = new[] { 0f, 0f, 0f, 0f }, gesture = "pinch" };
        var invalidPacket = new PosePacketData();
        if (left) { invalidPacket.leftHand = invalidPose; invalidPacket.leftGesture = "pinch"; }
        else { invalidPacket.rightHand = invalidPose; invalidPacket.rightGesture = "pinch"; }
        Set(tracking, "<CurrentPacket>k__BackingField", invalidPacket);
        Invoke(controller, "LateUpdate");
        Require(grip.IsCalibrated && !grip.IsControlling, "invalid packet preserves controller calibration");
        Set(controller, "calibrateGripOnAcquisition", false);
        Quaternion manualOffset = Quaternion.Euler(12f, 35f, -18f);
        Set(controller, "rotationOffset", new Vector3(12f, 35f, -18f));
        feed(neutralHand, "pinch");
        SameRotation(toolObject.transform.rotation, neutralHand * manualOffset, "manual fallback remains available");
        Require(grip.IsCalibrated, "manual mode does not erase learned grip");
        Set(controller, "calibrateGripOnAcquisition", true);
        feed(neutralHand, "pinch");
        feed(neutralHand, "pinch");
        Set(grip, "recoveryStartedAt", Time.unscaledTime - 0.3f);
        feed(neutralHand, "pinch");
        SameRotation(toolObject.transform.rotation, neutralTool, "return to automatic mode restores original mapping");
        Require(toolObject.transform.localScale == new Vector3(0.7f, 5f, 5f), "model scale preserved");

        // Moving the local holding point, including a nested transform, must
        // never change wrist calibration or inherit a wrong model scale.
        fingerAttachment = true;
        Vector3 localGrip = new Vector3(-.1f, .019f, .0423f);
        Set(controller, "localGripPosition", localGrip);
        for (int i = 0; i < 12; i++)
        {
            Quaternion delta = Quaternion.Euler(i * 11f, -i * 7f, i * 9f);
            feed(delta * neutralHand, "pinch");
            SameRotation(toolObject.transform.rotation, delta * neutralTool, "finger attachment keeps wrist axes");
            Require(Vector3.Distance(toolObject.transform.TransformPoint(localGrip),
                position + toolObject.transform.rotation * offset) < .00002f,
                "model holding point follows grip through compound rotations and nonuniform scale");
        }
        var holder = new GameObject("Nested grip parent");
        holder.transform.SetParent(toolObject.transform, false);
        holder.transform.localPosition = new Vector3(.12f, -.03f, .04f);
        holder.transform.localRotation = Quaternion.Euler(13f, 24f, 31f);
        holder.transform.localScale = new Vector3(.5f, 1.2f, .8f);
        var marker = new GameObject("Grip point");
        marker.transform.SetParent(holder.transform, false);
        marker.transform.localPosition = new Vector3(.1f, .02f, -.05f);
        Set(controller, "gripPoint", marker.transform);
        feed(neutralHand, "pinch");
        Require(Vector3.Distance(marker.transform.position, position + neutralTool * offset) < .00002f,
            "assigned nested grip point takes precedence over model-local fallback");
        Quaternion beforeLoss = toolObject.transform.rotation;
        Vector3 positionBeforeLoss = toolObject.transform.position;
        feed(neutralHand, "open");
        Require(toolObject.transform.position == positionBeforeLoss, "open hand freezes grip position");
        SameRotation(toolObject.transform.rotation, beforeLoss, "open hand freezes orientation");
        position += new Vector3(.4f, -.2f, .3f);
        feed(neutralHand, "pinch");
        Require(toolObject.transform.position == positionBeforeLoss, "first returning grip cannot move tool");
        feed(neutralHand, "pinch");
        Set(grip, "recoveryStartedAt", Time.unscaledTime - .3f);
        feed(neutralHand, "pinch");
        Require(Vector3.Distance(marker.transform.position, position + neutralTool * offset) < .00002f,
            "recovered grip aligns to saved holding point");
        SameRotation(Get<Quaternion>(grip, "gripRotation"), savedGrip, "finger recovery retains original neutral");
        fingerAttachment = false;
        feed(neutralHand, "pinch");
        Require(Vector3.Distance(toolObject.transform.position, position + neutralTool * offset) < .00002f,
            "legacy packets preserve original model-origin positioning even with a configured grip point");
        fingerAttachment = true;
        Set(tracking, "useFingerGripPosition", false);
        feed(neutralHand, "pinch");
        Require(Vector3.Distance(toolObject.transform.position, position + neutralTool * offset) < .00002f,
            "palm-mode switch restores original model-origin positioning");

        UnityEngine.Object.DestroyImmediate(toolObject);
        UnityEngine.Object.DestroyImmediate(anchorObject);
        UnityEngine.Object.DestroyImmediate(trackingObject);
        Debug.Log("PASS " + controllerType.Name + " repeated tracking, gesture, timeout and disable/re-enable recovery");
    }

    private static float[] Array(Quaternion q) => new[] { q.x, q.y, q.z, q.w };

    private static void CheckFingerGripMapping()
    {
        var go = new GameObject("Finger mapping validation");
        var mapper = go.AddComponent<CoordinateMapper>();
        Set(mapper, "matchCameraView", false);
        var tracking = go.AddComponent<TrackingManager>();
        Set(tracking, "coordinateMapper", mapper);
        var anchorObject = new GameObject("Finger mapping anchor");
        var anchor = anchorObject.AddComponent<HandAnchor>();
        Invoke(anchor, "Awake");
        Quaternion deliveredRotation = Quaternion.identity;
        tracking.OnLeftHandUpdated += (pose, position, rotation) =>
        {
            anchor.UpdatePose(position, rotation, pose.tracked);
            deliveredRotation = rotation;
        };
        var process = typeof(TrackingManager).GetMethod("ProcessHandData", BindingFlags.Instance | BindingFlags.NonPublic);
        var packet = JsonUtility.FromJson<PosePacketData>(
            "{\"leftHand\":{\"tracked\":true,\"position\":[-0.4,0.2,0.3],\"gripPosition\":[0.0,0.1,0.3],\"rotation\":[0,0,0,1],\"gesture\":\"pinch\"}}");
        Action send = () => process.Invoke(tracking, new object[] { packet });
        send();
        Require(anchor.IsTracked && tracking.UsesFingerGripPosition(packet.leftHand), "new UDP grip field selects attachment");
        Vector3 mappedGrip = Get<Vector3>(anchor, "targetPosition");
        Require(Vector3.Distance(mappedGrip, mapper.MapPosition(packet.leftHand.gripPosition)) < .00001f,
            "finger position uses the existing coordinate mapper");
        Require(Mathf.Abs(mappedGrip.y - mapper.MapPosition(packet.leftHand.position).y) < .00001f,
            "below-camera height remains palm depth");
        SameRotation(deliveredRotation, mapper.MapRotation(packet.leftHand.rotation), "finger position does not alter rotation mapping");
        packet.leftHand.gripPosition = new[] { float.NaN, 0f, .3f };
        send();
        Require(!anchor.IsTracked, "nonfinite attachment pauses immediately instead of falling back to palm");
        packet.leftHand.gripPosition = new[] { .1f };
        send();
        Require(!anchor.IsTracked, "malformed attachment pauses immediately");
        packet.leftHand.gripPosition = null;
        send();
        Require(anchor.IsTracked && !tracking.UsesFingerGripPosition(packet.leftHand), "older senders remain supported");
        Require(Vector3.Distance(Get<Vector3>(anchor, "targetPosition"), mapper.MapPosition(packet.leftHand.position)) < .00001f,
            "legacy sender uses exact original palm mapping");
        packet.leftHand.gripPosition = new[] { .2f, .3f, .4f };
        Set(tracking, "useFingerGripPosition", false);
        send();
        Require(Vector3.Distance(Get<Vector3>(anchor, "targetPosition"), mapper.MapPosition(packet.leftHand.position)) < .00001f,
            "inspector palm-mode switch preserves original coordinate mapping");
        UnityEngine.Object.DestroyImmediate(anchorObject);
        UnityEngine.Object.DestroyImmediate(go);
        Debug.Log("PASS optional finger-grip packets, original height/rotation, invalid data freeze and legacy fallback");
    }

    private static void CheckWorkspaceHeight()
    {
        var cameraObject = new GameObject("Workspace test camera");
        var camera = cameraObject.AddComponent<Camera>();
        camera.transform.position = new Vector3(1f, 4f, -3f);
        camera.transform.rotation = Quaternion.Euler(36.935f, 0.006f, 0.009f);
        camera.transform.localScale = new Vector3(5f, 1.451059f, 5f);
        camera.fieldOfView = 31.896944f;
        camera.aspect = 16f / 9f;
        var mapperObject = new GameObject("Workspace test mapper");
        var mapper = mapperObject.AddComponent<CoordinateMapper>();
        Set(mapper, "targetCamera", camera);
        var inputs = new[] { new float[] { 0f, 0f, 0f }, new float[] { -1f, -1f, -0.8f },
            new float[] { 1f, 1f, 0.8f }, new float[] { .25f, -.3f, .15f } };
        Vector3 originalCenter = mapper.MapPosition(inputs[0]);
        Quaternion rotation = mapper.MapRotation(Array(Quaternion.Euler(31f, -52f, 19f)));
        foreach (var input in inputs)
        {
            Set(mapper, "workspaceHeightOffset", 0f);
            Vector3 original = mapper.MapPosition(input);
            Set(mapper, "workspaceHeightOffset", .85f);
            Vector3 shifted = mapper.MapPosition(input);
            Require(Vector3.Distance(shifted, original + Vector3.up * .85f) < .00001f,
                "workspace raised without changing gain, range, X or Z");
            SameRotation(mapper.MapRotation(Array(Quaternion.Euler(31f, -52f, 19f))), rotation,
                "workspace height does not change hand rotation conversion");
        }
        Vector3 center = mapper.MapPosition(inputs[0]);
        Require(center.y > 1.2f && center.y < 1.3f, "neutral workspace matches authored tool height");
        Debug.Log("PASS closer-camera workspace: neutral Y " + originalCenter.y + " -> " + center.y +
            "; movement extents and rotation unchanged");
        UnityEngine.Object.DestroyImmediate(mapperObject);
        UnityEngine.Object.DestroyImmediate(cameraObject);
    }

    private static void CheckWorkspaceWarnings()
    {
        Require(WorkspaceRangeHUD.GetEdges(new Rect(.2f, .2f, .5f, .5f), .08f) ==
            WorkspaceRangeHUD.Edge.None, "center workspace has no warning");
        var left = WorkspaceRangeHUD.GetEdges(new Rect(.03f, .2f, .1f, .2f), .08f);
        Require(WorkspaceRangeHUD.ReturnDirection(left, false).Contains("RIGHT"), "left edge asks for right movement");
        var top = WorkspaceRangeHUD.GetEdges(new Rect(.3f, .93f, .1f, .1f), .08f);
        Require(WorkspaceRangeHUD.ReturnDirection(top, false).Contains("LOWER"), "overlift asks to lower hand");
        Require(WorkspaceRangeHUD.GetEdges(new Rect(.3f, .93f, .1f, .1f), 0f) !=
            WorkspaceRangeHUD.Edge.None, "partially off-screen tool is outside");
        Require(WorkspaceRangeHUD.ReturnDirection(WorkspaceRangeHUD.Edge.Right, true).Contains("LEFT"), "webcam right edge");
        Require(WorkspaceRangeHUD.ReturnDirection(WorkspaceRangeHUD.Edge.Bottom, true).Contains("BACK"), "webcam top edge returns toward user");
        Require(WorkspaceRangeHUD.ReturnDirection(WorkspaceRangeHUD.Edge.Top, true).Contains("FORWARD"), "webcam bottom edge returns away from user");
        var cameraObject = new GameObject("Range warning camera");
        var camera = cameraObject.AddComponent<Camera>();
        camera.fieldOfView = 60f;
        camera.aspect = 16f / 9f;
        Require(WorkspaceRangeHUD.ProjectBounds(camera, new Bounds(new Vector3(0, 0, 5), Vector3.one), out Rect rect), "visible tool bounds project");
        Require(WorkspaceRangeHUD.GetEdges(rect, .08f) == WorkspaceRangeHUD.Edge.None, "central mesh fits display");
        Require(!WorkspaceRangeHUD.ProjectBounds(camera, new Bounds(new Vector3(0, 0, -5), Vector3.one), out _), "behind-camera mesh is outside");
        Require(WorkspaceRangeHUD.ProjectBounds(camera, new Bounds(new Vector3(0, 5, 5), Vector3.one), out rect), "above-screen bounds project");
        Require((WorkspaceRangeHUD.GetEdges(rect, 0f) & WorkspaceRangeHUD.Edge.Top) != 0, "whole mesh above view warns");
        var trackingObject = new GameObject("Range test tracking");
        var tracking = trackingObject.AddComponent<TrackingManager>();
        Set(tracking, "<LastPacketTime>k__BackingField", Time.unscaledTime);
        var hudObject = new GameObject("Range test HUD");
        var hud = hudObject.AddComponent<WorkspaceRangeHUD>();
        Set(hud, "tracking", tracking);
        Set(hud, "view", camera);
        var tool = new GameObject("Range test tool");
        tool.transform.position = new Vector3(0, 0, 5);
        object status = Get<object>(hud, "left");
        object otherStatus = Get<object>(hud, "right");
        var update = typeof(WorkspaceRangeHUD).GetMethod("UpdateStatus", BindingFlags.Instance | BindingFlags.NonPublic);
        Func<object, string> message = s => (string)s.GetType().GetField("Message").GetValue(s);
        var pose = new HandPose { tracked = true, imageBounds = new[] { .01f, .3f, .2f, .7f } };
        update.Invoke(hud, new object[] { status, tool.transform, pose });
        Require(message(status).Contains("RIGHT"), "live webcam warning reaches HUD");
        Require(message(otherStatus) == "", "left warning does not affect right hand");
        update.Invoke(hud, new object[] { status, tool.transform, null });
        Require(message(status).Contains("TRACKING LOST") && message(status).Contains("RIGHT"), "lost hand retains last return direction");
        pose.imageBounds = new[] { .3f, .3f, .7f, .7f };
        update.Invoke(hud, new object[] { status, tool.transform, pose });
        status.GetType().GetField("ClearSince").SetValue(status, Time.unscaledTime - .3f);
        update.Invoke(hud, new object[] { status, tool.transform, pose });
        Require(message(status) == "", "warning clears after safe recovery");
        Set(tracking, "<LastPacketTime>k__BackingField", Time.unscaledTime - 1f);
        update.Invoke(hud, new object[] { status, tool.transform, pose });
        Require(message(status).Contains("TRACKING LOST"), "stopped UDP stream is not live tracking");
        UnityEngine.Object.DestroyImmediate(tool);
        UnityEngine.Object.DestroyImmediate(hudObject);
        UnityEngine.Object.DestroyImmediate(trackingObject);
        UnityEngine.Object.DestroyImmediate(cameraObject);
        Debug.Log("PASS viewport boundaries, mesh extents and directional guidance");
    }

    private static void SameRotation(Quaternion actual, Quaternion expected, string message)
    {
        // Compare transformed basis vectors to handle q/-q and small floating-point
        // errors without the near-zero angle precision limits of acos.
        Require(Vector3.Distance(actual * Vector3.right, expected * Vector3.right) < 0.00003f &&
            Vector3.Distance(actual * Vector3.up, expected * Vector3.up) < 0.00003f &&
            Vector3.Distance(actual * Vector3.forward, expected * Vector3.forward) < 0.00003f, message);
    }

    private static void Require(bool condition, string message)
    {
        assertions++;
        if (!condition) throw new Exception(message);
    }

    private static void Set(object target, string name, object value)
    {
        FieldInfo field = target.GetType().GetField(name, BindingFlags.Instance | BindingFlags.NonPublic);
        if (field == null) throw new Exception("Missing field: " + name);
        field.SetValue(target, value);
    }

    private static T Get<T>(object target, string name)
    {
        return (T)target.GetType().GetField(name, BindingFlags.Instance | BindingFlags.NonPublic).GetValue(target);
    }

    private static void Invoke(object target, string name)
    {
        target.GetType().GetMethod(name, BindingFlags.Instance | BindingFlags.NonPublic).Invoke(target, null);
    }
}
