import json
import math
from unittest import TestCase, mock

from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.test import APIClient

from routing.clients import tomtom
from routing.clients.tomtom import Route
from routing.simplify import distance_to_segment_m, simplify

from .test_api import DEST, ORIGIN, future
from .weather_mock import mock_open_meteo


def winding(amplitude, n=3000):
    """A dense wiggly line from ORIGIN to DEST."""
    return [
        (41.88 + amplitude * math.sin(i / n * 40) * math.sin(math.pi * i / n), -87.63 + 2.63 * i / n)
        for i in range(n + 1)
    ]


class SimplifyTests(TestCase):
    def test_straight_line_collapses_to_endpoints(self):
        line = [(41.0 + i * 0.001, -87.0) for i in range(100)]
        self.assertEqual(simplify(line), [line[0], line[-1]])

    def test_tolerance_decides_what_is_kept(self):
        # 0.0004 deg of latitude is ~44 m, 0.0005 is ~56 m.
        for offset, kept in ((0.0004, 2), (0.0005, 3)):
            with self.subTest(offset=offset):
                self.assertEqual(len(simplify([(41, -87), (41 + offset, -86.9), (41, -86.8)])), kept)

    def test_every_dropped_point_is_within_50_m(self):
        full = winding(0.1)
        slim = simplify(full)
        self.assertLess(len(slim), len(full) / 3)
        self.assertEqual((slim[0], slim[-1]), (full[0], full[-1]))
        seg = 0
        for p in full:
            if seg + 2 < len(slim) and p[1] > slim[seg + 1][1]:
                seg += 1
            self.assertLessEqual(distance_to_segment_m(p, slim[seg], slim[seg + 1]), 50.0)

    def test_short_and_closed_lines(self):
        self.assertEqual(simplify([(1, 1), (2, 2)]), [(1, 1), (2, 2)])
        loop = [(41, -87), (41.1, -87), (41, -87)]
        self.assertEqual(simplify(loop), loop)


class SimplificationDoesNotAffectResultsTests(SimpleTestCase):
    def plan(self):
        cache.clear()
        routes = [Route(150 * 1609.344, s * 3600, winding(a)) for a, s in ((0.3, 2.5), (0.1, 2.8), (-0.2, 3.1))]
        with mock.patch.object(tomtom, "geocode", side_effect=[ORIGIN, DEST]), \
             mock.patch.object(tomtom, "truck_routes", return_value=routes), \
             mock_open_meteo(lambda lat, lon: "wind_50" if lat > 42.0 else "wind_40" if lon > -86 else "calm"):
            resp = APIClient().post("/api/routes/", {
                "origin": "a", "destination": "b", "departure": self.departure,
                "load_lb": 35_000, "interval_miles": 10,
            }, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        return resp.json()

    def test_identical_with_and_without_simplification(self):
        self.departure = future().isoformat()
        with_it = self.plan()
        with mock.patch("routing.services.simplify", side_effect=lambda pts: pts):
            without = self.plan()

        for a, b in zip(with_it["routes"], without["routes"]):
            self.assertNotIn("geometry", a)  # the full shape is not sent
            self.assertEqual(len(b["geometry_simplified"]), 3001)  # simplification really was off
            self.assertLess(len(a["geometry_simplified"]), 3001)
            for field in ("mile", "eta", "level"):
                self.assertEqual([c[field] for c in a["checkpoints"]], [c[field] for c in b["checkpoints"]])
        self.assertEqual(with_it["recommended_index"], without["recommended_index"])
        levels = {c["level"]["label"] for r in with_it["routes"] for c in r["checkpoints"]}
        self.assertGreater(len(levels), 1)  # the scenario has real risk differences to compare

        # Nothing else in the response differs either.
        for data in (with_it, without):
            for r in data["routes"]:
                del r["geometry_simplified"]
        self.assertEqual(json.dumps(with_it), json.dumps(without))
