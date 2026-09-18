import math
import logging

from filters.needle_rotation_filter import NeedleRotationFilter
from .palm_geometry import PalmGeometryValidator

log = logging.getLogger(__name__)

# Landmarks required for palm orientation and grip geometry.
# Wrist + palm MCPs for orientation: 0, 5, 9, 17
# Thumb + index + middle pads for needle pinch: 4, 7, 8, 11, 12
# Ring MCP for probe grasp width: 13
ESSENTIAL_LANDMARKS = frozenset((0, 4, 5, 7, 8, 9, 11, 12, 13, 17))

# Non-essential landmarks (ring/pinky fingertips and intermediate joints)
# are clip-tolerant: they never freeze control if they cross the camera frame.
CLIP_TOLERANT_LANDMARKS = frozenset((1, 2, 3, 6, 10, 14, 15, 16, 18, 19, 20))


class RecoveryGate:
    """Pause on invalid observations; isolated return frames cannot resume control.

    Geometry validation distinguishes *definite invalidity* (missing data,
    collapsed palm, degenerate orientation) from *uncertainty* (plausible pose differing
    from historical baseline).
    - Definite invalidity immediately pauses and resets confirmation.
    - Uncertain poses are evaluated as recovery candidates so that 3 consistent frames
      can confirm and adopt a new stable grip without lockout.
    """

    def __init__(self):
        self.paused = False
        self.count = 0
        self.since = None
        self.previous = None
        self.last_time = None
        self.accepted_rotation = None
        self.accepted_time = None
        self.recovery_confirmed = False
        self.palm_validator = PalmGeometryValidator()
        self.last_reject_reason = None

    def pause(self, reason=None):
        self.paused = True
        self.count = 0
        self.since = None
        self.previous = None
        self.recovery_confirmed = False
        self.last_reject_reason = reason

    def accept(self, observation, now, frame_width=None, frame_height=None, hand_label=None):
        # Reset the one-frame transition flag at the start of every call.
        self.recovery_confirmed = False
        self.last_reject_reason = None

        f_w = frame_width or observation.get("frame_width") or 1280
        f_h = frame_height or observation.get("frame_height") or 720

        points = observation.get("landmarks", [])
        palm = observation.get("palm_center") or {}
        q = (observation.get("orientation") or {}).get("quaternion") or {}
        rotation = NeedleRotationFilter.normalize([q.get(k, 0.) for k in ("x", "y", "z", "w")])
        valid = (not observation.get("held", False) and observation.get("tracked", True)
                 and len(points) == 21 and rotation is not None
                 and all(math.isfinite(palm.get(k, float("nan"))) for k in ("x", "y", "z"))
                 and all(math.isfinite(p.get(k, float("nan"))) for p in points for k in ("x", "y", "z")))

        if not valid:
            self.pause("invalid_data")
            return False

        # Essential landmarks must be strictly inside the frame (with hysteresis
        # margin after clipping). Non-essential fingertips and joints are allowed
        # to touch or cross the edge without freezing a valid grip.
        margin = .015 if self.paused else 0.
        for i in ESSENTIAL_LANDMARKS:
            p = points[i]
            if not (margin <= p["x"] <= 1-margin and margin <= p["y"] <= 1-margin):
                self.pause("essential_landmark_clipped")
                return False

        # Palm geometry and orientation conditioning validation
        geo_result = self.palm_validator.validate(points, palm_center=palm, now=now,
                                                  frame_width=f_w, frame_height=f_h)

        # 1. Definite structural reject: collapsed knuckles, degenerate orientation, NaN
        if not geo_result["accepted"] and geo_result["definite"]:
            self.pause(geo_result.get("reason", "definite_geometry_fault"))
            return False

        # 2. Plausible pose differing from historical baseline (uncertain deviation):
        # When active, transition to paused so recovery candidate accumulation confirms it.
        if not geo_result["accepted"]:
            reason = geo_result.get("reason", "geometry_deviation")
            self.last_reject_reason = reason
            if not self.paused:
                self.paused = True
                self.count = 0
                self.previous = None

        # 3. Active clean tracking
        if not self.paused:
            near_edge = any(p["x"] < .08 or p["x"] > .92 or p["y"] < .08 or p["y"] > .92
                           for p in points)
            if near_edge and self.accepted_rotation is not None:
                elapsed = max(0., now - self.accepted_time)
                if NeedleRotationFilter.angle(rotation, self.accepted_rotation) > max(12., 360.*elapsed):
                    self.pause("edge_rotation_spike")
                    return False
            self.palm_validator.update_reference(points, palm_center=palm, now=now,
                                                 frame_width=f_w, frame_height=f_h)
            self.accepted_rotation, self.accepted_time = rotation, now
            return True

        # 4. Recovery candidate accumulation
        # Both clean frames AND plausible poses differing from history accumulate!
        candidate = ([palm[k] for k in ("x", "y", "z")], rotation)
        coherent = (self.previous is not None and now - self.last_time <= .35
                    and math.dist(candidate[0], self.previous[0]) <= .15
                    and NeedleRotationFilter.angle(candidate[1], self.previous[1]) <= 25.)
        if not coherent:
            self.count, self.since = 0, now
        self.previous, self.last_time = candidate, now
        self.count += 1

        # Three consecutive coherent observations are sufficient confirmation
        if self.count < 3:
            self.last_reject_reason = "recovery_pending"
            return False

        self.paused = False
        self.recovery_confirmed = True
        if not geo_result["accepted"]:
            # Confirm and adopt the new stable pose as baseline
            self.palm_validator.force_reference(points, palm_center=palm, now=now,
                                                frame_width=f_w, frame_height=f_h)
        else:
            self.palm_validator.update_reference(points, palm_center=palm, now=now,
                                                 frame_width=f_w, frame_height=f_h)
        self.accepted_rotation, self.accepted_time = rotation, now
        return True
