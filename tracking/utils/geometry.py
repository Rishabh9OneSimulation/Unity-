import math
import numpy as np

def euclidean_distance_3d(p1, p2):
    """Calculates 3D Euclidean distance between two dict points or 3D vectors."""
    if isinstance(p1, dict) and isinstance(p2, dict):
        return math.sqrt((p1["x"] - p2["x"])**2 + (p1["y"] - p2["y"])**2 + (p1.get("z", 0.0) - p2.get("z", 0.0))**2)
    p1 = np.array(p1)
    p2 = np.array(p2)
    return float(np.linalg.norm(p1 - p2))

def clamp(val, min_val, max_val):
    """Clamps value between min_val and max_val."""
    return max(min_val, min(val, max_val))
