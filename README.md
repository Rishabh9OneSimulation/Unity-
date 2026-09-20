# Unity-

## Finger grip attachment

The Training scene positions the instruments at the finger grip rather than the
palm centroid. Restart the Python tracker and restart Unity Play mode together
after this update. Calibrate at your normal working height, holding the probe
grip in the left hand and a steady three-finger needle pinch in the right.

The existing movement scales, palm-based height, wrist rotation, neutral-grip
calibration and recovery remain in use. See
[Finger grip attachment](Tests/GripCalibration/FingerGripAttachment.md) for the
attachment definitions, model holding points, validation and palm-mode fallback.

## Hand tracking with the webcam below your hands

The Training scene enables **Camera Below Hands** on the **CoordinateMapper**
component of the TrackingSystem object. The webcam should look upward, with a
forward reach moving toward the top of its image.

| Physical movement | Unity movement |
| --- | --- |
| Left / right | X (same direction as before) |
| Forward, away from you / back toward you | +Z / -Z |
| Up, away from the webcam / down toward the webcam | +Y / -Y |

Below-hand mode uses the Unity camera's reference plane to center and size the
workspace, then applies movement along world X/Y/Z so a tilted Unity camera does
not mix height and forward travel. **Viewport Scale X** adjusts horizontal travel,
**Viewport Scale Y** adjusts forward/back travel, and **Depth Scale** adjusts
up/down travel. **Invert Z** reverses forward/back travel if the webcam image is
mounted the other way around. Disable **Camera Below Hands** for the original
front-facing webcam mapping.

After changing camera placement, restart the Python tracker and hold both hands
in the ready pose for calibration before controlling the instruments. Keep the
webcam fixed after calibration. Height is estimated from apparent palm size, so
it can still vary with tracking noise or changes in hand shape.

## Probe and needle grip orientation

Each instrument learns its grip once per session from your neutral hand pose and
its scene orientation. The saved grip is independent of whether control is active.
The first grip uses the rotation you set before Play, including the model's full
tilt and tip direction. No additional 180-degree flip is needed.

1. Before Play, orient the probe and needle as you want to hold them in your
   neutral working grip. **Save the Training scene** to keep those poses.
2. Start tracking and enter Play mode. Form your usual **neutral** pinch or grab
   for each tool and hold it steady for about **0.25 seconds** (at least three fresh
   tracked poses). Each hand calibrates independently.
3. The tool keeps its reference orientation when acquired. Wrist movement then
   rotates it by the same world-space movement, including combined tilts.
4. Opening the hand, losing tracking or temporarily disabling a controller freezes
   the tool and keeps its calibration for the rest of the session. After two fresh
   valid tracked poses return, the tool blends over **0.2 seconds** toward the
   orientation calculated using its original grip. Returning your hand to neutral
   returns the tool to neutral, even if it was tilted when tracking stopped.
   Switching between allowed pinch/grab gestures does not redefine neutral.

To redo a grip from the original scene orientation during Play, open the
**Probe Controller** or **Needle Controller** component's context menu and choose
**Recalibrate Grip to Scene Pose (Play Mode)**, then hold the desired grip steady.
This explicitly resets only the selected tool's orientation calibration. A new
Play session also starts a new calibration; ordinary tracking interruptions do not.

**Calibrate Grip On Acquisition** defaults to enabled. Its nested **Grip
Calibration** settings control initial hold time, angular tolerance, required
recovery samples and recovery blend time.
The old manual **Rotation Offset** is used only when automatic grip calibration
is disabled. Changes made in Play mode are temporary; save persistent settings
and the desired starting poses outside Play mode.

Calibration computes `grip = inverse(neutralHand) * neutralTool` once, then follows
`currentHand * grip`. Recovery smoothing never changes that saved grip. It
preserves the existing position mapping and camera-axis conversion. Webcam hand
tracking still needs a clearly visible, steady grip;
the reference pose supplies the desired tool alignment for that grip.

### Regression checks

From the project root, run `./Tests/GripCalibration/Run-Validation.ps1` in
PowerShell. This runs the grip checks in a separate headless Unity project under
`Temp/GripPersistenceValidation`, using copies of the current runtime scripts.
The checks exercise repeated tracking loss, return to neutral, gesture changes,
controller disable/re-enable, explicit calibration reset and independent grips.
The test scene does not need a webcam or a running Python tracker.
