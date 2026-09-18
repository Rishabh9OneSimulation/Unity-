import numpy as np

def slerp(q1, q2, t):
    """Spherical linear interpolation between two quaternions q1 and q2 [x, y, z, w]."""
    q1 = np.array(q1, dtype=float)
    q2 = np.array(q2, dtype=float)

    dot = np.dot(q1, q2)

    if dot < 0.0:
        q2 = -q2
        dot = -dot

    if dot > 0.9995:
        result = q1 + t * (q2 - q1)
        return (result / np.linalg.norm(result)).tolist()

    theta_0 = np.arccos(dot)
    theta = theta_0 * t

    sin_theta_0 = np.sin(theta_0)
    sin_theta = np.sin(theta)

    s0 = np.cos(theta) - dot * sin_theta / sin_theta_0
    s1 = sin_theta / sin_theta_0

    return ((s0 * q1) + (s1 * q2)).tolist()
