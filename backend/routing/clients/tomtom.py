"""TomTom Search (geocoding) and Routing (truck mode) client."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import quote

import requests
from django.conf import settings
from django.core.cache import cache

from .errors import ExternalAPIError, InputError

GEOCODE_URL = "https://api.tomtom.com/search/2/geocode/{query}.json"
ROUTE_URL = "https://api.tomtom.com/routing/1/calculateRoute/{locations}/json"
LB_TO_KG = 0.4536
_LATLON_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


@dataclass(frozen=True)
class Place:
    query: str
    label: str
    lat: float
    lon: float


@dataclass(frozen=True)
class Route:
    length_meters: float
    travel_seconds: float
    points: list[tuple[float, float]]


def _key() -> str:
    key = settings.TOMTOM_API_KEY
    if not key:
        raise ExternalAPIError("TOMTOM_API_KEY is not set. Add it to .env (see README).")
    return key


def _error_text(resp: requests.Response) -> str:
    try:
        body = resp.json()
    except ValueError:
        return resp.text[:300]
    err = body.get("error") or body.get("detailedError") or {}
    if isinstance(err, dict):
        return err.get("description") or err.get("message") or str(err)[:300]
    return str(err)[:300]


def geocode(query: str) -> Place:
    """Geocode free text. A literal "lat, lon" is accepted without a lookup."""
    m = _LATLON_RE.match(query)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            return Place(query, f"{lat:.5f}, {lon:.5f}", lat, lon)

    cache_key = "geo:" + query.strip().lower()
    hit = cache.get(cache_key)
    if hit:
        return hit

    try:
        resp = requests.get(
            GEOCODE_URL.format(query=quote(query.strip(), safe="")),
            params={"key": _key(), "limit": 1},
            timeout=settings.HTTP_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise ExternalAPIError(f"TomTom Search request failed: {exc}") from exc
    if resp.status_code != 200:
        raise ExternalAPIError(f"TomTom Search error {resp.status_code}: {_error_text(resp)}")

    results = resp.json().get("results") or []
    if not results:
        raise InputError(f'Could not find a location for "{query}".')
    r = results[0]
    place = Place(
        query=query,
        label=(r.get("address") or {}).get("freeformAddress") or query,
        lat=float(r["position"]["lat"]),
        lon=float(r["position"]["lon"]),
    )
    cache.set(cache_key, place, settings.GEOCODE_CACHE_SECONDS)
    return place


def truck_routes(origin: Place, destination: Place, depart_at: datetime, load_lb: float) -> list[Route]:
    """Up to 3 truck routes (best + 2 alternatives). Fewer if TomTom finds fewer."""
    locations = f"{origin.lat},{origin.lon}:{destination.lat},{destination.lon}"
    params = {
        "key": _key(),
        "travelMode": "truck",
        "vehicleCommercial": "true",
        "vehicleWeight": int(round(load_lb * LB_TO_KG)),
        "maxAlternatives": 2,
        "routeType": "fastest",
    }
    # TomTom rejects departAt in the past; "now" is the default when omitted.
    if depart_at > datetime.now(timezone.utc):
        params["departAt"] = depart_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")

    try:
        resp = requests.get(
            ROUTE_URL.format(locations=locations), params=params, timeout=settings.HTTP_TIMEOUT_SECONDS
        )
    except requests.RequestException as exc:
        raise ExternalAPIError(f"TomTom Routing request failed: {exc}") from exc
    if resp.status_code == 400:
        raise InputError(f"TomTom could not route this trip: {_error_text(resp)}")
    if resp.status_code != 200:
        raise ExternalAPIError(f"TomTom Routing error {resp.status_code}: {_error_text(resp)}")

    routes = []
    for r in resp.json().get("routes") or []:
        points = [
            (float(p["latitude"]), float(p["longitude"]))
            for leg in r.get("legs") or []
            for p in leg.get("points") or []
        ]
        summary = r.get("summary") or {}
        if len(points) < 2 or not summary.get("travelTimeInSeconds"):
            continue
        routes.append(
            Route(
                length_meters=float(summary["lengthInMeters"]),
                travel_seconds=float(summary["travelTimeInSeconds"]),
                points=points,
            )
        )
    if not routes:
        raise InputError("TomTom returned no truck route between these locations.")
    return routes[:3]
