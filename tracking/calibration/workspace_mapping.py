import numpy as np

class WorkspaceMapping:
    """Maps normalized camera coordinates [0, 1] into Unity 3D workspace simulation coordinates."""

    def __init__(self, scale_x: float = 2.0, scale_y: float = 2.0, scale_z: float = 1.0):
        self.scale_x = scale_x
        self.scale_y = scale_y
        self.scale_z = scale_z

    def map_point(self, point_dict: dict) -> list:
        """Converts normalized {x, y, z} into Unity [X, Y, Z] centered workspace coordinates."""
        if not point_dict:
            return [0.0, 0.0, 0.0]

        # Centered around 0.5 normalized camera space
        u_x = (point_dict.get("x", 0.5) - 0.5) * self.scale_x
        u_y = -(point_dict.get("y", 0.5) - 0.5) * self.scale_y  # Flip Y for Unity 3D coordinate system
        # Invert Z: Forward (closer to camera) moves outside of screen (-Z toward camera), Backward moves into back side
        u_z = -point_dict.get("z", 0.0) * self.scale_z

        return [round(float(u_x), 4), round(float(u_y), 4), round(float(u_z), 4)]
