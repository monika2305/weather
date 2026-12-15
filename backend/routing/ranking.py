"""Pure route summary and recommendation logic.

Ordering (earlier keys win):
  1. fewest No Travel miles  (any > 0 marks the route "Not recommended")
  2. fewest Severe miles
  3. fewest High miles
  4. lowest average risk (mile-weighted mean of checkpoint levels, 0–4)
  5. shortest travel time
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

from .risk import Level

# Miles and averages are rounded before comparing so float noise
# (e.g. 9.999999 vs 10.0) never decides a ranking.
MILES_PRECISION = 2
RISK_PRECISION = 4


@dataclass(frozen=True)
class RouteSummary:
    no_travel_miles: float
    severe_miles: float
    high_miles: float
    moderate_miles: float
    low_miles: float
    avg_risk: float
    travel_seconds: float

    @property
    def not_recommended(self) -> bool:
        return self.no_travel_miles > 0

    def sort_key(self) -> tuple:
        return (
            round(self.no_travel_miles, MILES_PRECISION),
            round(self.severe_miles, MILES_PRECISION),
            round(self.high_miles, MILES_PRECISION),
            round(self.avg_risk, RISK_PRECISION),
            self.travel_seconds,
        )


def summarize(checkpoints: Iterable[tuple[Level, float]], travel_seconds: float) -> RouteSummary:
    """Summarize a route from (overall level, segment miles) pairs."""
    miles = {level: 0.0 for level in Level}
    weighted = 0.0
    total = 0.0
    for level, segment in checkpoints:
        miles[level] += segment
        weighted += int(level) * segment
        total += segment
    return RouteSummary(
        no_travel_miles=miles[Level.NO_TRAVEL],
        severe_miles=miles[Level.SEVERE],
        high_miles=miles[Level.HIGH],
        moderate_miles=miles[Level.MODERATE],
        low_miles=miles[Level.LOW],
        avg_risk=weighted / total if total else 0.0,
        travel_seconds=travel_seconds,
    )


@dataclass(frozen=True)
class Recommendation:
    order: list[int]  # route indices, best first
    recommended: int  # index of the best route
    all_not_recommended: bool  # every route has No Travel miles


def recommend(summaries: Sequence[RouteSummary]) -> Recommendation:
    if not summaries:
        raise ValueError("no routes to rank")
    # sorted() is stable, so exact ties keep TomTom's original order.
    order = sorted(range(len(summaries)), key=lambda i: summaries[i].sort_key())
    return Recommendation(
        order=order,
        recommended=order[0],
        all_not_recommended=all(s.not_recommended for s in summaries),
    )
