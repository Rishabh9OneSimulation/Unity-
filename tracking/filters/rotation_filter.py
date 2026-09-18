from utils.quaternion_utils import slerp

class RotationFilter:
    """Slerp Quaternion rotation filter to smooth 3D tool rotations."""

    def __init__(self, alpha: float = 0.65):
        self.alpha = alpha
        self.prev_quat = None

    def filter(self, quaternion: list) -> list:
        """Applies Slerp interpolation between previous and current quaternion [x, y, z, w]."""
        if not quaternion or len(quaternion) < 4:
            return [0.0, 0.0, 0.0, 1.0]

        if self.prev_quat is None:
            self.prev_quat = quaternion
            return quaternion

        filtered_q = slerp(self.prev_quat, quaternion, self.alpha)
        self.prev_quat = filtered_q
        return [round(float(v), 4) for v in filtered_q]
