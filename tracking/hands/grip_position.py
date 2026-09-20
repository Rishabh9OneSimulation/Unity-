"""Finger attachment positions, separate from palm pose/depth and wrist rotation."""
import math
from collections import deque
from statistics import median

from filters.position_filter import OneEuroFilter1D


class GripPosition:
    """Smooth only the palm-to-grip image offset; preserve the palm motion pipeline.

    The thumb opposes the index/middle pads. The needle uses the tips; the
    probe uses the distal pad centers to represent the space around its handle.
    The definition stays fixed across pinch/grab transitions. No finger Z is
    substituted for the calibrated palm-size depth estimate.
    """

    def __init__(self, hand_label):
        self.hand_label = hand_label
        self.filters = [OneEuroFilter1D(), OneEuroFilter1D()]
        self.samples = deque(maxlen=3)
        self.offset = None

    @staticmethod
    def center(landmarks, hand_label):
        if not landmarks or len(landmarks) != 21:
            return None
        indices = (4, 7, 8, 11, 12)
        if not all(math.isfinite(landmarks[i].get(k, float("nan")))
                   for i in indices for k in ("x", "y")):
            return None
        result = {}
        for axis in ("x", "y"):
            thumb = landmarks[4][axis]
            index = landmarks[8][axis]
            middle = landmarks[12][axis]
            if hand_label == "Left":
                index = (index + landmarks[7][axis]) * .5
                middle = (middle + landmarks[11][axis]) * .5
            result[axis] = .5 * thumb + .25 * index + .25 * middle
        return result

    def pause(self):
        # Keep filter history through loss; a first returning fingertip spike
        # must not become the median just because the sample window was cleared.
        self.samples.clear()
        if self.offset is not None:
            self.samples.extend([tuple(self.offset)] * 2)

    def update(self, landmarks, palm, filtered_palm, mapper, gesture, dt):
        center = self.center(landmarks, self.hand_label)
        if center is None:
            self.pause()
            return None
        # Opening the hand releases control in Unity. Do not learn the spread
        # fingertips as a new attachment while the instrument is released.
        if gesture in ("pinch", "grab") or (gesture == "neutral" and self.offset is not None):
            grip = mapper.map_point(dict(center, z=palm["z"]))
            base = mapper.map_point(palm)
            self.samples.append(tuple(grip[i] - base[i] for i in range(2)))
            sample = [median(p[i] for p in self.samples) for i in range(2)]
            self.offset = [f.filter(v, dt) for f, v in zip(self.filters, sample)]
        else:
            self.pause()
        if self.offset is None:
            return None
        return [round(filtered_palm[0] + self.offset[0], 4),
                round(filtered_palm[1] + self.offset[1], 4), filtered_palm[2]]
