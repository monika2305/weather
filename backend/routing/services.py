"""Glue between the API clients and the pure risk/ranking/sampling modules."""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from .clients import openmeteo, tomtom
from .clients.errors import ExternalAPIError, InputError
from .ranking import RouteSummary, recommend, summarize
from .risk import Level, assess
from .sampling import (
    METERS_PER_MILE,
    average_speed_mph,
    eta_at,
    nearest_hour,
    sample_checkpoints,
)
from .simplify import simplify

FORECAST_DAYS = 16
DEPARTURE_GRACE = timedelta(minutes=15)
HEATMAP_HOURS = 48
HEATMAP_TARGET_POINTS = 100
ROUTE_LABELS = "ABC"


def forecast_horizon(now: datetime | None = None) -> datetime:
    """Last hour Open-Meteo forecasts: 16 days counted from today 00:00 UTC."""
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return today + timedelta(days=FORECAST_DAYS) - timedelta(hours=1)


def validate_departure(departure: datetime, now: datetime | None = None) -> None:
    now = now or datetime.now(timezone.utc)
    if departure < now - DEPARTURE_GRACE:
        raise InputError("Departure time is in the past. Choose a time from now onward.")
    if departure > forecast_horizon(now):
        raise InputError(
            f"Departure is beyond the {FORECAST_DAYS}-day forecast window "
            f"(latest forecast hour is {forecast_horizon(now):%Y-%m-%d %H:%M} UTC)."
        )


def _level(level: Level) -> dict:
    return {"value": int(level), "label": level.label}


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _summary_json(s: RouteSummary, interval: int) -> dict:
    return {
        "interval_miles": interval,
        "no_travel_miles": round(s.no_travel_miles, 1),
        "severe_miles": round(s.severe_miles, 1),
        "high_miles": round(s.high_miles, 1),
        "moderate_miles": round(s.moderate_miles, 1),
        "low_miles": round(s.low_miles, 1),
        "avg_risk": round(s.avg_risk, 3),
        "travel_seconds": s.travel_seconds,
        "not_recommended": s.not_recommended,
    }


def plan_trip(origin_q: str, destination_q: str, departure: datetime, load_lb: float, interval: int) -> dict:
    validate_departure(departure)
    origin = tomtom.geocode(origin_q)
    destination = tomtom.geocode(destination_q)
    routes = tomtom.truck_routes(origin, destination, departure, load_lb)
    horizon = forecast_horizon()

    built = []
    for route in routes:
        avg_mph = average_speed_mph(route.length_meters, route.travel_seconds)
        cps = sample_checkpoints(route.points, interval)
        etas = [eta_at(departure, c.mile, avg_mph) for c in cps]
        hours = [nearest_hour(e) for e in etas]
        if max(hours) > horizon:
            raise InputError(
                "This trip does not fit inside the 16-day forecast: the last checkpoint ETA is "
                f"{max(etas):%Y-%m-%d %H:%M} UTC but forecasts end at {horizon:%Y-%m-%d %H:%M} UTC. "
                "Choose an earlier departure."
            )
        built.append((route, avg_mph, cps, etas, hours))

    checkpoints_out = []
    summaries = []
    for route, avg_mph, cps, etas, hours in built:
        # One batched request per route covering all of its checkpoint hours.
        forecasts = openmeteo.fetch_hourly([(c.lat, c.lon) for c in cps], min(hours), max(hours))
        rows = []
        for c, eta, hour, series in zip(cps, etas, hours, forecasts):
            wx = next((w for w in series if w.time == hour), None)
            if wx is None:
                raise ExternalAPIError(f"No forecast available for {hour:%Y-%m-%d %H:%M} UTC at mile {c.mile:.0f}.")
            a = assess(wx.wind_mph, wx.rain_in_hr, wx.snow_in_hr, load_lb)
            rows.append(
                {
                    "mile": round(c.mile, 1),
                    "segment_miles": round(c.segment_miles, 2),
                    "lat": round(c.lat, 5),
                    "lon": round(c.lon, 5),
                    "eta": _iso(eta),
                    "forecast_hour": _iso(hour),
                    "wind_mph": wx.wind_mph,
                    "gust_mph": wx.gust_mph,
                    "rain_in_hr": round(wx.rain_in_hr, 3),
                    "snow_in_hr": round(wx.snow_in_hr, 3),
                    "wind_level": _level(a.wind),
                    "wind_threshold_level": _level(a.wind_threshold),
                    "rain_level": _level(a.rain),
                    "snow_level": _level(a.snow),
                    "level": _level(a.overall),
                    "overrides": a.overrides,
                    "_overall": a.overall,
                    "_segment": c.segment_miles,
                }
            )
        summaries.append(summarize([(r["_overall"], r["_segment"]) for r in rows], route.travel_seconds))
        for r in rows:
            del r["_overall"], r["_segment"]
        checkpoints_out.append(rows)

    rec = recommend(summaries)
    rank_of = {idx: pos + 1 for pos, idx in enumerate(rec.order)}

    routes_out = []
    lats, lons = [], []
    for i, (route, avg_mph, cps, etas, hours) in enumerate(built):
        lats += [p[0] for p in route.points]
        lons += [p[1] for p in route.points]
        routes_out.append(
            {
                "index": i,
                "label": f"Route {ROUTE_LABELS[i]}",
                "length_miles": round(route.length_meters / METERS_PER_MILE, 1),
                "travel_seconds": route.travel_seconds,
                "avg_speed_mph": round(avg_mph, 1),
                "departure": _iso(departure),
                "arrival": _iso(departure + timedelta(seconds=route.travel_seconds)),
                "rank": rank_of[i],
                "recommended": i == rec.recommended,
                "summary": _summary_json(summaries[i], interval),
                "geometry_simplified": [[round(lat, 5), round(lon, 5)] for lat, lon in simplify(route.points)],
                "checkpoints": checkpoints_out[i],
            }
        )

    notices = []
    if len(routes_out) < 3:
        notices.append(
            f"TomTom returned {len(routes_out)} truck route{'s' if len(routes_out) != 1 else ''} "
            "for this trip (up to 3 were requested). Only real routes are shown."
        )
    if rec.all_not_recommended:
        notices.append(
            "Every route has No Travel miles. The least-bad route is highlighted, "
            "but no route is safe to drive at this departure time."
        )

    return {
        "origin": vars(origin),
        "destination": vars(destination),
        "departure": _iso(departure),
        "load_lb": load_lb,
        "interval_miles": interval,
        "recommended_index": rec.recommended,
        "all_not_recommended": rec.all_not_recommended,
        "notices": notices,
        "bbox": {"south": min(lats), "west": min(lons), "north": max(lats), "east": max(lons)},
        "routes": routes_out,
    }


def _grid(south: float, west: float, north: float, east: float, target: int) -> tuple[list[float], list[float]]:
    """Grid of about `target` points with roughly square cells (in miles)."""
    mid_lat = math.radians((south + north) / 2)
    height = max(north - south, 1e-3)
    width = max((east - west) * max(math.cos(mid_lat), 0.1), 1e-3)
    rows = max(2, math.ceil(math.sqrt(target * height / width)))
    cols = max(2, round(target / rows))
    lats = [south + (north - south) * r / (rows - 1) for r in range(rows)]
    lons = [west + (east - west) * c / (cols - 1) for c in range(cols)]
    return lats, lons


def build_heatmap(south: float, west: float, north: float, east: float, departure: datetime, load_lb: float) -> dict:
    validate_departure(departure)
    pad_lat = max((north - south) * 0.1, 0.25)
    pad_lon = max((east - west) * 0.1, 0.25)
    south, north = max(south - pad_lat, -89.9), min(north + pad_lat, 89.9)
    west, east = max(west - pad_lon, -180), min(east + pad_lon, 180)
    # Round outward to 0.1 degrees. Forecasts are cached by location and day, so the same trip
    # gets the same grid, and the cached forecasts, even if TomTom's route shifts slightly.
    south, west = math.floor(south * 10) / 10, math.floor(west * 10) / 10
    north, east = math.ceil(north * 10) / 10, math.ceil(east * 10) / 10

    lats, lons = _grid(south, west, north, east, HEATMAP_TARGET_POINTS)
    coords = [(lat, lon) for lat in lats for lon in lons]

    start = nearest_hour(departure.astimezone(timezone.utc))  # same rounding as checkpoints
    end = min(start + timedelta(hours=HEATMAP_HOURS), forecast_horizon())
    hours = []
    h = start
    while h <= end:
        hours.append(h)
        h += timedelta(hours=1)

    series = openmeteo.fetch_hourly(coords, start, end)  # one batched request

    points = []
    for (lat, lon), rows in zip(coords, series):
        by_time = {w.time: w for w in rows}
        levels = []
        for hour in hours:
            w = by_time.get(hour)
            levels.append(int(assess(w.wind_mph, w.rain_in_hr, w.snow_in_hr, load_lb).overall) if w else None)
        points.append({"lat": round(lat, 4), "lon": round(lon, 4), "levels": levels})

    return {
        # Times shown next to the slider: the trip's departure + N hours. Forecasts are on whole
        # UTC hours, so the data behind each label is from the nearest hour (30 min off at most).
        "hours": [_iso(departure + timedelta(hours=i)) for i in range(len(hours))],
        "grid": {"rows": len(lats), "cols": len(lons),
                 "lat_step": (lats[1] - lats[0]) if len(lats) > 1 else 0,
                 "lon_step": (lons[1] - lons[0]) if len(lons) > 1 else 0},
        "bbox": {"south": south, "west": west, "north": north, "east": east},
        "points": points,
    }
