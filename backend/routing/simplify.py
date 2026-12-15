"""Pure Douglas–Peucker line simplification, for display only.

Checkpoints and ETAs are always computed from the full-resolution shape.
"""
from __future__ import annotations

import math

METERS_PER_DEGREE = 111_194.93  # one degree of latitude on a 6,371 km sphere
DEFAULT_TOLERANCE_M = 50.0


def distance_to_segment_m(p, a, b) -> float:
    """Distance in metres from p to segment ab, on a flat plane local to p."""
    kx = METERS_PER_DEGREE * math.cos(math.radians(p[0]))
    ax, ay = (a[1] - p[1]) * kx, (a[0] - p[0]) * METERS_PER_DEGREE
    bx, by = (b[1] - p[1]) * kx, (b[0] - p[0]) * METERS_PER_DEGREE
    dx, dy = bx - ax, by - ay
    length_sq = dx * dx + dy * dy
    t = 0.0 if length_sq == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length_sq))
    return math.hypot(ax + t * dx, ay + t * dy)


def simplify(points: list[tuple[float, float]], tolerance_m: float = DEFAULT_TOLERANCE_M) -> list[tuple[float, float]]:
    """Drop points that lie within `tolerance_m` of the simplified line. Endpoints are kept."""
    if len(points) < 3:
        return list(points)
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]  # explicit stack: routes have 10,000+ points
    while stack:
        first, last = stack.pop()
        worst, index = tolerance_m, None
        for i in range(first + 1, last):
            d = distance_to_segment_m(points[i], points[first], points[last])
            if d > worst:
                worst, index = d, i
        if index is not None:
            keep.add(index)
            stack += [(first, index), (index, last)]
    return [points[i] for i in sorted(keep)]
