"""Pure geometry and timing helpers: checkpoints along a route and their ETAs."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

EARTH_RADIUS_MILES = 3958.7613
METERS_PER_MILE = 1609.344
ALLOWED_INTERVALS_MILES = (10, 25, 50)


def haversine_miles(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(h)))


@dataclass(frozen=True)
class Checkpoint:
    lat: float
    lon: float
    mile: float  # distance from origin along the route
    segment_miles: float  # miles this checkpoint represents (the stretch before it)


def sample_checkpoints(points: list[tuple[float, float]], interval_miles: float) -> list[Checkpoint]:
    """Place a checkpoint every `interval_miles` along the polyline, plus the destination.

    Each checkpoint covers the stretch of road before it, so the segment lengths
    sum to the polyline's total length.
    """
    if interval_miles <= 0:
        raise ValueError("interval must be positive")
    if len(points) < 2:
        raise ValueError("a route needs at least two points")

    checkpoints: list[Checkpoint] = []
    travelled = 0.0
    next_mark = interval_miles
    prev_mark = 0.0

    for start, end in zip(points, points[1:]):
        seg = haversine_miles(start, end)
        while seg > 0 and travelled + seg >= next_mark:
            frac = (next_mark - travelled) / seg
            lat = start[0] + (end[0] - start[0]) * frac
            lon = start[1] + (end[1] - start[1]) * frac
            checkpoints.append(Checkpoint(lat, lon, next_mark, next_mark - prev_mark))
            prev_mark = next_mark
            next_mark += interval_miles
        travelled += seg

    remainder = travelled - prev_mark
    # Always end at the destination. Skip it only if a checkpoint already sits there.
    if remainder > 1e-6 or not checkpoints:
        dest = points[-1]
        checkpoints.append(Checkpoint(dest[0], dest[1], travelled, remainder))
    return checkpoints


def average_speed_mph(length_meters: float, travel_seconds: float) -> float:
    if travel_seconds <= 0:
        raise ValueError("travel time must be positive")
    return (length_meters / METERS_PER_MILE) / (travel_seconds / 3600)


def eta_at(departure: datetime, mile: float, avg_speed_mph: float) -> datetime:
    """ETA = departure + distance / average speed."""
    if avg_speed_mph <= 0:
        raise ValueError("speed must be positive")
    return departure + timedelta(hours=mile / avg_speed_mph)


def nearest_hour(moment: datetime) -> datetime:
    """Round to the nearest whole hour (half past rounds up)."""
    floored = moment.replace(minute=0, second=0, microsecond=0)
    if moment - floored >= timedelta(minutes=30):
        return floored + timedelta(hours=1)
    return floored
