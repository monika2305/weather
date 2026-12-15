"""Pure risk classification: weather thresholds and load overrides.

No I/O, no Django imports. Every interval is half-open: the lower bound is
inclusive and the upper bound exclusive, so every real value maps to exactly
one level (e.g. 34.9 mph is Moderate, 35.0 mph is High).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum


class Level(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return LEVEL_LABELS[self]


LEVEL_LABELS = {
    Level.LOW: "Low",
    Level.MODERATE: "Moderate",
    Level.HIGH: "High",
    Level.SEVERE: "Severe",
    Level.NO_TRAVEL: "No Travel",
}

# Lower bounds (inclusive) of Moderate, High, Severe, No Travel.
WIND_MPH_BOUNDS = (25.0, 35.0, 45.0, 55.0)
RAIN_IN_HR_BOUNDS = (0.10, 0.25, 0.50, 1.00)
SNOW_IN_HR_BOUNDS = (0.5, 1.0, 2.0, 3.0)

# Load override rules.
HEAVY_LOAD_NO_TRAVEL_LB = 30_000  # wind in [45, 55) and load > this -> No Travel
HEAVY_LOAD_SEVERE_LB = 40_000  # wind in [35, 45) and load > this -> Severe


def _classify(value: float, bounds: tuple[float, float, float, float]) -> Level:
    if value is None:
        raise ValueError("weather value is missing")
    if value < 0:
        raise ValueError(f"weather value cannot be negative: {value}")
    level = Level.LOW
    for i, lower in enumerate(bounds, start=1):
        if value >= lower:
            level = Level(i)
    return level


def classify_wind(mph: float) -> Level:
    return _classify(mph, WIND_MPH_BOUNDS)


def classify_rain(in_per_hr: float) -> Level:
    return _classify(in_per_hr, RAIN_IN_HR_BOUNDS)


def classify_snow(in_per_hr: float) -> Level:
    return _classify(in_per_hr, SNOW_IN_HR_BOUNDS)


def wind_load_override(wind_mph: float, load_lb: float) -> tuple[Level, str | None]:
    """Return the minimum level the load rules impose for this wind, and why.

    Returns (Level.LOW, None) when no override applies.
    """
    if wind_mph >= 55:
        return Level.NO_TRAVEL, "Wind ≥ 55 mph: No Travel for any load"
    if 45 <= wind_mph < 55 and load_lb > HEAVY_LOAD_NO_TRAVEL_LB:
        return Level.NO_TRAVEL, "Wind 45–54 mph with load > 30,000 lb: No Travel"
    if 35 <= wind_mph < 45 and load_lb > HEAVY_LOAD_SEVERE_LB:
        return Level.SEVERE, "Wind 35–44 mph with load > 40,000 lb: Severe"
    return Level.LOW, None


@dataclass(frozen=True)
class Assessment:
    wind: Level  # after load override
    wind_threshold: Level  # before load override
    rain: Level
    snow: Level
    overall: Level
    overrides: list[str] = field(default_factory=list)


def assess(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> Assessment:
    """Classify one checkpoint. Overall level is the worst of wind, rain and snow."""
    if load_lb is None or load_lb < 0:
        raise ValueError(f"load must be a non-negative number: {load_lb}")
    wind_threshold = classify_wind(wind_mph)
    rain = classify_rain(rain_in_hr)
    snow = classify_snow(snow_in_hr)

    override_level, reason = wind_load_override(wind_mph, load_lb)
    wind = max(wind_threshold, override_level)
    overrides = [reason] if reason and override_level > wind_threshold else []

    return Assessment(
        wind=wind,
        wind_threshold=wind_threshold,
        rain=rain,
        snow=snow,
        overall=max(wind, rain, snow),
        overrides=overrides,
    )
