# Workspace warnings and pose recovery

Restart the Python tracker and restart Unity Play mode to load both sides of this change.
The warning overlay installs automatically in Play mode and standalone builds.

## Behavior

- Each hand has its own warning at the bottom of the Unity display.
- Yellow warnings start within 8% of the Unity viewport boundary, using renderer
  bounds so a needle tip can trigger a warning before its origin leaves the view.
- Webcam warnings start within 6% of an image edge, using all supplied landmarks.
  These follow the existing mirrored, below-hand camera setup.
- Red warnings indicate an instrument/hand crossing a boundary or tracking loss.
- On tracking loss, retain the last known return direction. If there was no edge
  warning, ask the user to return to the calibrated working area; do not infer
  the current position of an invisible hand.
- A stopped packet stream becomes tracking loss after 0.3 seconds.
- Warnings clear after 0.2 seconds safely inside the boundaries.

The overlay is advisory: it never clamps positions, rotates models, or resets
calibration. A tool outside the display continues following valid hand poses.
Held/replayed Python landmarks now pause both tools instead of counting as fresh
tracking. Existing Unity grip persistence, fresh-sample confirmation and rotation
recovery are retained. Normal tracked position/rotation mapping is unchanged.

## Edge flicker protection

Python rejects clipped/nonfinite observations before they reach either tool's
filters. A missed or rejected observation pauses that hand independently. Returning
requires at least three consecutive coherent observations over 80 ms; isolated
detected frames cannot repeatedly restart recovery. After a pause, all landmarks
must be at least 1.5% inside the webcam image to avoid repeated edge crossings.

Within 8% of a webcam edge, sudden rotation jumps exceeding the larger of 12 degrees
or 360 degrees/second require this same confirmation. Center-workspace rotation
filters and axes are unchanged. A real sustained new pose can recover normally.
Position blends from the last published position over 150 ms after recovery.
Saved grip calibration is never rewritten. This intentionally trades a brief
pause near unreliable edges for avoiding isolated angle flips.

Synthetic edge sequences are covered by `tracking/tests/test_edge_recovery.py`,
including repeated angle spikes, alternating loss/reappearance, clipping margins,
deliberate sustained turns and independent position recovery. These tests do not
prove the cause of every possible real-camera landmark error.

The same measured hand orientation maps back to the same tool orientation with
the saved grip. A monocular camera cannot guarantee identical measurements after
occlusion; actual wrist changes and estimation noise still affect the result.

## Validation

Run `Tests/GripCalibration/Run-Validation.ps1` for isolated Unity checks, including
both controllers leaving/returning at extreme positions, repeated tracking-loss
recovery, saved-grip invariance, directional warnings and stopped packet streams.
Python checks are in `tracking/tests/test_needle_tracking.py`,
`tracking/tests/test_ready_pose_calibration.py` and
`tracking/tests/test_wrist_rotation_verification.py`.

Live acceptance: calibrate once, keep a pinch and steady wrist orientation, move
each tool toward all edges, then outside and back. Confirm per-hand guidance and
unchanged returned orientation. Repeat with actual webcam loss and verify that
no new grip calibration occurs. Test both hands simultaneously and at the intended
display resolution. Automated checks do not replace this live-camera test.
