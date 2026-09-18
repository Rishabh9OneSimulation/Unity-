import math
import time


class NeedleGestureDetector:
    """Right-hand precision grip; thumb, index and middle pads can form a tripod.

    Contact takes priority over extended ring/pinky fingers. Entry is immediate;
    wider release thresholds and a short ambiguity grace prevent OPEN flicker.
    The probe continues to use its original gesture detector.
    """

    def __init__(self):
        self.reset()

    def reset(self):
        self.gesture = "neutral"
        self.last_contact = float("-inf")
        self.open_samples = 0

    def detect(self, landmarks, frame_width=1280, frame_height=720, now=None):
        now = time.monotonic() if now is None else now
        if not landmarks or len(landmarks) < 21:
            self.reset()
            return self.gesture

        # MediaPipe x/z use width units; y uses height units.
        aspect = frame_height / frame_width if frame_width > 0 else 1.0
        points = [(p["x"], p["y"] * aspect, p.get("z", 0.0)) for p in landmarks]
        if not all(math.isfinite(v) for p in points for v in p):
            self.reset()
            return self.gesture

        def distance(a, b, dimensions=3):
            return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(dimensions)))

        scale = (distance(points[0], points[9]) + distance(points[5], points[17])) / 2
        if scale < 1e-5:
            self.reset()
            return self.gesture

        def pad_distance(tip, dip, dimensions):
            # Closest point on the distal finger pad, excluding the PIP knuckle.
            a, b, thumb = points[dip], points[tip], points[4]
            ab = [b[i] - a[i] for i in range(dimensions)]
            length_sq = sum(v * v for v in ab)
            t = (sum((thumb[i] - a[i]) * ab[i] for i in range(dimensions)) /
                 length_sq) if length_sq > 1e-12 else 0.0
            t = max(0.0, min(1.0, t))
            closest = [a[i] + t * ab[i] for i in range(dimensions)]
            return distance(thumb, closest, dimensions) / scale

        index3, middle3 = pad_distance(8, 7, 3), pad_distance(12, 11, 3)
        index2, middle2 = pad_distance(8, 7, 2), pad_distance(12, 11, 2)
        fingers3 = distance(points[8], points[12]) / scale
        fingers2 = distance(points[8], points[12], 2) / scale

        def contact(multiplier):
            tripod3 = (index3 < 0.46 * multiplier and middle3 < 0.54 * multiplier and
                       fingers3 < 0.55 * multiplier)
            # Allow moderate inferred-depth error, but not arbitrary overlap of
            # fingers that are far apart along camera Z.
            tripod2 = (index2 < 0.28 * multiplier and middle2 < 0.34 * multiplier and
                       fingers2 < 0.38 * multiplier and
                       max(index3, middle3, fingers3) < 0.90 * multiplier)
            two_finger = (min(index3, middle3) < 0.28 * multiplier or
                          (index2 < 0.18 * multiplier and index3 < 0.65 * multiplier) or
                          (middle2 < 0.18 * multiplier and middle3 < 0.65 * multiplier))
            return tripod3 or tripod2 or two_finger

        if contact(1.0) or (self.gesture == "pinch" and contact(1.25)):
            self.gesture = "pinch"
            self.last_contact = now
            self.open_samples = 0
            return self.gesture

        extended = 0
        curled = 0
        for mcp, pip, tip in ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)):
            wrist_tip = distance(points[0], points[tip])
            wrist_pip = distance(points[0], points[pip])
            reach = distance(points[mcp], points[tip]) / scale
            extended += (wrist_tip > wrist_pip * 1.05 and
                         distance(points[mcp], points[tip]) > distance(points[mcp], points[pip]) * 1.10)
            curled += reach < 0.88 or (wrist_tip < wrist_pip * 1.05 and reach < 0.98)

        clearly_open = extended >= 3 and min(index3, middle3) > 0.50
        if clearly_open:
            self.open_samples += 1
            if self.gesture != "pinch" or self.open_samples >= 2:
                self.gesture = "open"
            return self.gesture

        self.open_samples = 0
        if self.gesture == "pinch" and now - self.last_contact <= 0.12:
            return "pinch"
        self.gesture = "grab" if curled >= 3 else "neutral"
        return self.gesture
