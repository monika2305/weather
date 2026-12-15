"""Stand-in for Open-Meteo's HTTP endpoint, driven by the synthetic fixtures."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

SEVERE = Path(__file__).parent / "fixtures" / "severe"


def load(name):
    return json.loads((SEVERE / f"{name}.json").read_text(encoding="utf-8"))


def mock_open_meteo(pick):
    """Patch requests.post. `pick(lat, lon)` names the fixture to serve at a point.

    Going through HTTP-shaped payloads exercises the real parsing code.
    """

    def post(url, data=None, timeout=None):
        fmt = "%Y-%m-%dT%H:%M"
        hour = datetime.strptime(data["start_hour"], fmt).replace(tzinfo=timezone.utc)
        end = datetime.strptime(data["end_hour"], fmt).replace(tzinfo=timezone.utc)
        times = []
        while hour <= end:
            times.append(int(hour.timestamp()))
            hour += timedelta(hours=1)
        out = []
        for lat, lon in zip(data["latitude"].split(","), data["longitude"].split(",")):
            loc = load(pick(float(lat), float(lon)))
            loc["hourly"] = {k: v * len(times) for k, v in loc["hourly"].items()}
            loc["hourly"]["time"] = times
            out.append(loc)
        # Open-Meteo returns a bare object, not a list, for a single location.
        return mock.Mock(status_code=200, json=lambda: out if len(out) > 1 else out[0])

    return mock.patch("routing.clients.openmeteo.requests.post", side_effect=post)
