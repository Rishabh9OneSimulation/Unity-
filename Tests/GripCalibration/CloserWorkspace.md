# Closer-camera workspace

## Setup

Restart Python and Unity Play mode after updating. Hold both hands steadily at
the comfortable working distance with every fingertip and wrist inside the
camera image. Use the normal probe grip and the needle's three-finger pinch.
The tracker displays `Working distance calibrated - reference saved` when it has
captured a stable reference. It retains that reference through movement and
tracking loss; it does not continuously recenter the tools.

The neutral height in the Training scene is raised by 0.85 Unity units, from
approximately 0.39 to 1.24, close to the average authored tool height. Adjust
`TrackingSystem > CoordinateMapper > Workspace Height Offset` if another scene
needs a different resting height. This offsets the workspace; it does not scale
or clamp movement.

## What changed

- Initial hand separation uses 8%-90% of image width instead of a fixed
  250-750-pixel gate. This supports closer visible hands and other resolutions.
- Acquisition requires stable palm positions and palm sizes for 0.4 seconds.
  Held, invalid, or clipped poses cannot establish a new reference.
- The existing shared palm-size baseline is captured at the user's chosen
  distance; no 45 cm measurement is assumed. Obsolete centimetre settings were
  replaced with the actual image-relative acquisition settings.
- Palm geometry receives the actual capture width/height instead of assuming
  every camera frame is 16:9.
- Workspace height changes only world Y in below-camera viewport mapping.

Rotation, gestures, instrument ownership, hand identity, filter coefficients,
X/Z mapping, movement gains, and the existing depth output limits remain unchanged.
This position adjustment applies to both tools.

## Lenovo 300 FHD webcam at 20 cm

Lenovo specifies a 95-degree diagonal field of view:
https://store.lenovo.com/in/en/lenovo-300-fhd-webcam-gxc1e71383-5601-1.html

For an uncropped 16:9 image at a plane 20 cm above the lens, the pinhole-model
estimate is approximately 38 cm wide by 21 cm deep. Actual coverage depends on
capture cropping and lens distortion; hand size uses part of this area. The
webcam is fixed-focus, so sharpness at 20 cm must also be checked in the preview.

Software preserves the virtual movement range, but cannot retain the diagram's
45-60 cm physical width at 20 cm from this lens. If both hands cannot remain fully
visible and sharp, increase the distance. A 45-50 cm width alone needs roughly
24-26 cm in the ideal geometry, before allowing hand/edge margins.

## Validation

Run the Python ready-pose, needle, and wrist tests plus the isolated Unity grip
checks. Coverage includes close/narrow/wide calibration, resolution independence,
clipped-hand rejection, moving-hand rejection, retained references, closer-palm
neutral depth, unchanged depth range, unchanged rotation, and exact translation
of the full Unity workspace without changing its extents.

Live verification: calibrate at the chosen distance, move both tools through
left/right, up/down, and forward/back, then lose and regain tracking. Confirm
the neutral height stays fixed and both complete hands remain visible.
