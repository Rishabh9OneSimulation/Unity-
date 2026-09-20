# Finger grip attachment

## Start a session

Restart both the Python tracker and Unity Play mode. Hold both hands at the
normal working height for workspace calibration, then acquire the instruments
with your usual left probe grip and right three-finger pinch. The needle still
requires a steady initial pinch; saved rotation grips survive interruptions.

The palm centers can remain apart while the two finger holding points approach.
No artificial attraction, minimum separation, movement clamp or sensitivity
change is applied. Position the needle using its shaft and tip relative to the
probe; the two instrument origins do not need to coincide.

## Implementation

- Python retains the original `position` field and its filters unchanged. An
  optional `gripPosition` field adds a separately smoothed image-plane offset.
- Needle: midpoint between the thumb tip and the average index/middle tips.
- Probe: midpoint between the thumb tip and the average index/middle distal
  pad centers (each pad uses the tip and DIP joint).
- These definitions do not switch when the gesture changes between pinch and
  grab. Opening a hand stops learning spread-finger offsets. The offset uses a
  three-observation median and the existing One Euro filter coefficients;
  ordinary palm translation does not pass through another position filter.
- Rejected or replayed observations do not advance grip filtering. Recovery
  retains its history and protects against an isolated returning finger spike.
- Grip depth is exactly the filtered palm depth. Finger landmark depth does not
  change working height, depth gain or the below-camera axis conversion. This
  preserves the existing monocular depth approximation; it does not measure a
  separate physical height for each fingertip.
- Unity maps the selected point through the existing `CoordinateMapper` and
  `HandAnchor`. Rotation and gesture calibration code are unchanged.
- Controllers align the model's holding point to the hand grip after applying
  the existing tool rotation and optional position offset. Local model scale is
  included. A child `Grip Point` transform takes precedence over
  `Local Grip Position` when assigned.

The Training probe uses local `(-0.1, 0.019, 0.0423)`, inside the handle. This was
chosen by inspecting the imported mesh and its cross-section at local X = -0.1.
The needle retains `(0, 0, 0)`, at the existing hub. Authored scene positions,
rotations, scales, camera settings and workspace calibration are unchanged.
Holding-point alignment takes effect only during valid instrument control.

`TrackingSystem > Tracking Manager > Use Finger Grip Position` is enabled in
Training. Disabling it restores the original palm-to-model-origin behavior,
including skipping the model holding-point correction. Older Python senders
without `gripPosition` also retain that original behavior. A malformed supplied
grip position pauses its hand instead of jumping to the palm.

## Validation

From the project root:

```powershell
./tracking/.venv/Scripts/python.exe -B -m unittest discover -s tracking/tests
./Tests/GripCalibration/Run-Validation.ps1
```

The Python suite includes converging grip points with separated palms, unchanged
legacy output fields, unchanged translation gains and depth, independent hands,
gesture transitions, held observations, single-frame finger spikes and optional
packet serialization. Unity checks cover packet decoding/mapping, nonfinite
input, nonuniform scale, nested model holding points, compound wrist rotations,
release/recovery, saved neutral orientation and exact legacy fallback.

Live acceptance still requires the actual webcam: place the probe against the
phantom, bring the needle alongside it, rotate both wrists, open/regrip, and move
out of and back into view. Confirm that holding points follow the fingers while
height and neutral orientation stay familiar. Complete finger occlusion cannot
be resolved reliably by a single camera.
