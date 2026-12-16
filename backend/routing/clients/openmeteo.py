"""Open-Meteo hourly forecast client (free, no key).

Coordinates are sent in batches (POST, so URL length never limits a batch).
Units are requested as mph and inches, so the values compare directly with
the risk thresholds. Rain is `rain + showers` (large-scale + convective);
snow is `snowfall` (inches of snow per hour).

The free tier has minute, hourly and daily limits, and every location counts.
Whole UTC days are fetched and cached, so planning the same trip again with
another departure time on those days does not use up more of the limit.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import requests
from django.conf import settings
from django.core.cache import cache

from .errors import ExternalAPIError

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
HOURLY_VARS = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"
MAX_LOCATIONS_PER_REQUEST = 500
PRECIP_DECIMALS = 3
COORD_DECIMALS = 3  # ~100 m; also makes cache keys stable


@dataclass(frozen=True)
class HourlyWeather:
    time: datetime
    wind_mph: float
    gust_mph: float | None
    rain_in_hr: float
    snow_in_hr: float


def _fmt_hour(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M")


def _rate_limit_message(body: str) -> str:
    """Plain wording for HTTP 429, whose body says which limit was reached."""
    if "Daily" in body:
        return "Weather limit reached for today. Try again tomorrow."
    if "Hourly" in body:
        return "Weather limit reached for this hour. Try again in the next hour."
    return "Too many weather requests at once. Wait a minute and try again."


def _num(values, i):
    v = values[i] if values is not None and i < len(values) else None
    return None if v is None else float(v)


def _parse_location(loc: dict) -> list[HourlyWeather]:
    h = loc.get("hourly") or {}
    times = h.get("time") or []
    rows = []
    for i, t in enumerate(times):
        wind = _num(h.get("wind_speed_10m"), i)
        rain = _num(h.get("rain"), i)
        showers = _num(h.get("showers"), i)
        snow = _num(h.get("snowfall"), i)
        if wind is None or rain is None or snow is None:
            continue  # incomplete hour; caller reports it as unavailable
        rows.append(
            HourlyWeather(
                time=datetime.fromtimestamp(int(t), tz=timezone.utc),
                wind_mph=wind,
                gust_mph=_num(h.get("wind_gusts_10m"), i),
                # Round to Open-Meteo's own precision: 0.01 + 0.09 is 0.0999… in binary
                # floats, which would otherwise fall just under the 0.10 boundary.
                rain_in_hr=round(rain + (showers or 0.0), PRECIP_DECIMALS),
                snow_in_hr=snow,
            )
        )
    return rows


def fetch_hourly(
    coords: list[tuple[float, float]], start: datetime, end: datetime
) -> list[list[HourlyWeather]]:
    """Hourly forecasts for each coordinate, covering at least `start` to `end`.

    The range is widened to whole UTC days so the cache can be reused (see above).
    Returns one list per input coordinate, in the same order.
    """
    start = start.astimezone(timezone.utc).replace(hour=0)
    end = end.astimezone(timezone.utc).replace(hour=23)
    rounded = [(round(lat, COORD_DECIMALS), round(lon, COORD_DECIMALS)) for lat, lon in coords]
    start_s, end_s = _fmt_hour(start), _fmt_hour(end)
    results: list[list[HourlyWeather] | None] = [None] * len(rounded)

    missing = []
    for i, c in enumerate(rounded):
        hit = cache.get(f"om:{c[0]}:{c[1]}:{start_s}:{end_s}")
        if hit is not None:
            results[i] = hit
        else:
            missing.append(i)

    for chunk_start in range(0, len(missing), MAX_LOCATIONS_PER_REQUEST):
        idxs = missing[chunk_start : chunk_start + MAX_LOCATIONS_PER_REQUEST]
        data = {
            "latitude": ",".join(str(rounded[i][0]) for i in idxs),
            "longitude": ",".join(str(rounded[i][1]) for i in idxs),
            "hourly": HOURLY_VARS,
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "GMT",
            "timeformat": "unixtime",
            "start_hour": start_s,
            "end_hour": end_s,
        }
        try:
            resp = requests.post(FORECAST_URL, data=data, timeout=settings.WEATHER_TIMEOUT_SECONDS)
        except requests.Timeout as exc:
            raise ExternalAPIError("The weather service took too long to answer. Try again in a few minutes.") from exc
        except requests.RequestException as exc:
            raise ExternalAPIError(f"Open-Meteo request failed: {exc}") from exc
        if resp.status_code == 429:
            raise ExternalAPIError(_rate_limit_message(resp.text))
        if resp.status_code != 200:
            raise ExternalAPIError(f"Open-Meteo error {resp.status_code}: {resp.text[:300]}")
        payload = resp.json()
        locations = payload if isinstance(payload, list) else [payload]
        if len(locations) != len(idxs):
            raise ExternalAPIError("Open-Meteo returned an unexpected number of locations")
        for i, loc in zip(idxs, locations):
            rows = _parse_location(loc)
            results[i] = rows
            c = rounded[i]
            cache.set(f"om:{c[0]}:{c[1]}:{start_s}:{end_s}", rows, settings.FORECAST_CACHE_SECONDS)

    return results  # type: ignore[return-value]
