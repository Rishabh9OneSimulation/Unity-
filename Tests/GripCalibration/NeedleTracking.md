# Needle precision grip and stability

## Start a session

1. Restart the Python tracker after code changes, then restart Unity Play mode.
2. Present the right hand in its intended neutral needle grip: thumb, index and
   middle finger pads together. Hold the wrist steady until the needle HUD says
   `Grip calibrated` (at least 0.25 seconds of stable fresh observations).
3. The needle keeps the scene's authored orientation for that neutral hand pose.
   Subsequent pinch/grab changes and tracking recovery retain that calibration.
4. To deliberately change the neutral reference during Play, use the needle
   component's `Recalibrate Grip to Scene Pose (Play Mode)` context menu and hold
   the desired neutral pinch again.

The probe controller, left-hand gesture rules and filters, hand identity logic,
scene transforms, and camera/position mapping are unchanged. Moving the hands
toward each other uses the existing position mapping; no artificial minimum gap
or attraction is applied. Complete visual occlusion still requires tracking recovery.

## Needle changes

- Right-only fingertip/pad contact recognition, including a three-finger grip.
  Confident contact enters PINCH immediately; a single OPEN observation does not
  release an existing pinch. Actual hand opening still releases control.
- Initial needle calibration waits for a stable pinch, avoiding a fist reference
  being captured before the intended precision grip.
- Right-only quaternion smoothing, with a three-observation median to reject
  isolated angle spikes. Abrupt jumps require three consistent candidate poses.
  Sustained wrist turns still follow the same axes and saved grip.
- Short tracking losses pause control and retain the accepted rotation history,
  so a noisy returning observation cannot bypass the spike filter. This filter
  history is separate from the permanent session grip calibration in Unity.
- The median adds about one camera frame of rotation latency; abrupt large turns
  take additional observations to distinguish them from tracking errors.

## Automated validation

Run from the project root:

```powershell
python tracking/tests/test_needle_tracking.py
python tracking/tests/test_wrist_rotation_verification.py
python -m unittest tracking.tests.test_ready_pose_calibration
./Tests/GripCalibration/Run-Validation.ps1
```

Coverage includes immediate pinch entry, open release, wrist orientation and
distance variations, unchanged probe outputs, hand approach, noise rejection,
continuous turns, held packets, and noisy recovery. Unity checks include repeated
tracking loss/recovery, gesture transitions, independent calibration, disable and
re-enable, and the needle's initial pinch requirement.

## Live acceptance checks

- Hold a neutral pinch for several seconds: the needle should remain steady.
- Rotate in each direction, return to neutral, and repeat.
- Move the hands closer while keeping both visible: tool separation should shrink.
- Lose detection while rotated, return with the hand neutral, and repeat several
  times: the needle must return to the original neutral orientation.
- Open and pinch again; the saved neutral must not change.

The automated landmark/noise tests do not replace a live camera check. The supplied
screenshots contain overlays and stretched camera previews; they are insufficient
to establish the exact live landmark sequence that caused the reported flicker.
