import math
from collections import deque
from utils.quaternion_utils import slerp


class NeedleRotationFilter:
    """Time-based quaternion smoothing for the needle, without changing its axes.

    Small tremor receives more smoothing; intentional turns catch up faster.
    A three-pose median rejects isolated spikes; large jumps require three
    consistent observations. Tracking pauses retain the last accepted reference.

    When ``recovery_confirmed=True`` the filter seeds its history from the
    confirmed observation and applies adaptive smoothing without repeating
    the median/jump confirmation that the recovery gate already performed.
    """

    def __init__(self, min_cutoff=2.0, max_cutoff=12.0):
        self.min_cutoff = min_cutoff
        self.max_cutoff = max_cutoff
        self.reset()

    def reset(self):
        self.previous = None
        self.last_sample = None
        self.pending_jump = None
        self.pending_jump_samples = 0
        self.samples = deque(maxlen=3)

    def pause(self):
        """Discard incomplete observations, retaining the accepted rotation.

        Clearing all filter state on a dropout would let the first noisy return
        bypass spike rejection. Unity separately pauses control and blends its
        recovery without recalibrating the instrument.
        """
        self.pending_jump = None
        self.pending_jump_samples = 0
        self.samples.clear()
        if self.last_sample is not None:
            self.samples.extend([self.last_sample] * 3)

    @staticmethod
    def normalize(quaternion):
        if quaternion is None or len(quaternion) != 4:
            return None
        if not all(math.isfinite(v) for v in quaternion):
            return None
        norm = math.sqrt(sum(v * v for v in quaternion))
        return [v / norm for v in quaternion] if norm > 1e-6 else None

    @staticmethod
    def angle(a, b):
        dot = min(1.0, abs(sum(x * y for x, y in zip(a, b))))
        return math.degrees(2 * math.acos(dot))

    def filter(self, quaternion, dt, recovery_confirmed=False):
        sample = self.normalize(quaternion)
        if sample is None:
            return None
        if self.previous is None:
            self.previous = self.last_sample = sample
            self.samples.extend([sample] * 3)
            return sample

        if recovery_confirmed:
            # The recovery gate has already confirmed three consecutive coherent
            # observations. Seed the filter history from the confirmed pose and
            # skip the redundant median/jump rejection for this single call.
            self.pending_jump = None
            self.pending_jump_samples = 0
            self.samples.clear()
            self.samples.extend([sample] * 3)
            self.last_sample = sample
            # Keep self.previous (the last displayed rotation) so that the
            # adaptive Slerp below smoothly transitions toward the confirmed
            # pose instead of snapping.
        else:
            # Normal continuous tracking: median + jump rejection.
            self.samples.append(sample)
            # Quaternion medoid: pick the observed pose closest to the other two.
            sample = min(self.samples, key=lambda candidate:
                         sum(self.angle(candidate, other) for other in self.samples))

            jump_limit = max(15.0, 360.0 * max(0.0, dt))
            if self.angle(self.last_sample, sample) > jump_limit:
                consistent = self.pending_jump is not None and self.angle(self.pending_jump, sample) <= 25.0
                self.pending_jump_samples = self.pending_jump_samples + 1 if consistent else 1
                self.pending_jump = sample
                if self.pending_jump_samples < 3:
                    return list(self.previous)
            self.pending_jump = None
            self.pending_jump_samples = 0
            self.last_sample = sample

        # Adaptive smoothing: common to both recovery and normal paths.
        error = self.angle(self.previous, sample)
        speed = min(1.0, error / 30.0) ** 2
        cutoff = self.min_cutoff + (self.max_cutoff - self.min_cutoff) * speed
        alpha = 1.0 - math.exp(-2.0 * math.pi * cutoff * max(0.0, dt))
        self.previous = slerp(self.previous, sample, alpha)
        return list(self.previous)
