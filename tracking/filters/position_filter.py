import math
import numpy as np

class OneEuroFilter1D:
    def __init__(self, min_cutoff=1.0, beta=0.025, d_cutoff=1.0):
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self.x_prev = None
        self.dx_prev = 0.0

    def filter(self, x, dt):
        if self.x_prev is None:
            self.x_prev = x
            return x

        if dt <= 0:
            return self.x_prev

        dx = (x - self.x_prev) / dt
        edx = self._alpha(self.d_cutoff, dt) * dx + (1 - self._alpha(self.d_cutoff, dt)) * self.dx_prev
        cutoff = self.min_cutoff + self.beta * abs(edx)
        alpha = self._alpha(cutoff, dt)
        x_filtered = alpha * x + (1 - alpha) * self.x_prev

        self.x_prev = x_filtered
        self.dx_prev = edx
        return x_filtered

    def _alpha(self, cutoff, dt):
        tau = 1.0 / (2 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

class PositionFilter3D:
    """1 Euro Filter for 3D positions [X, Y, Z] to eliminate camera jitter while preserving motion speed."""

    def __init__(self, min_cutoff=1.0, beta=0.025):
        self.fx = OneEuroFilter1D(min_cutoff=min_cutoff, beta=beta)
        self.fy = OneEuroFilter1D(min_cutoff=min_cutoff, beta=beta)
        self.fz = OneEuroFilter1D(min_cutoff=min_cutoff, beta=beta)

    def filter(self, position: list, dt: float) -> list:
        if not position or len(position) < 3:
            return [0.0, 0.0, 0.0]

        x_filtered = self.fx.filter(position[0], dt)
        y_filtered = self.fy.filter(position[1], dt)
        z_filtered = self.fz.filter(position[2], dt)

        return [round(float(x_filtered), 4), round(float(y_filtered), 4), round(float(z_filtered), 4)]
