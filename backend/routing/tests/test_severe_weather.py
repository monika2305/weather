"""Severe-weather scenarios, from Open-Meteo-shaped fixtures through to the API response."""
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.test import APIClient

from routing.clients import tomtom

from .test_api import DEST, ORIGIN, future, straight_route
from .weather_mock import mock_open_meteo


class SevereWeatherTests(SimpleTestCase):
    def plan(self, routes, pick, load_lb=35_000, interval=10):
        cache.clear()
        with mock.patch.object(tomtom, "geocode", side_effect=[ORIGIN, DEST]), \
             mock.patch.object(tomtom, "truck_routes", return_value=routes), mock_open_meteo(pick):
            resp = APIClient().post("/api/routes/", {
                "origin": "Chicago", "destination": "Somewhere", "departure": future().isoformat(),
                "load_lb": load_lb, "interval_miles": interval,
            }, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        return resp.json()

    def test_fixture_levels(self):
        """(fixture, load) -> checkpoint level, and whether a load rule raised it."""
        cases = [
            ("calm", 80_000, "Low", False),
            ("wind_55", 0, "No Travel", False),
            ("wind_55", 35_000, "No Travel", False),
            ("wind_50", 35_000, "No Travel", True),
            ("wind_50", 30_001, "No Travel", True),
            ("wind_50", 30_000, "Severe", False),
            ("wind_40", 40_001, "Severe", True),
            ("wind_40", 40_000, "High", False),
            ("wind_40", 35_000, "High", False),
            ("heavy_rain", 0, "No Travel", False),
            ("rain_exactly_1_00", 0, "No Travel", False),
            ("rain_just_below_1_00", 0, "Severe", False),
            ("rain_sum_exactly_0_10", 0, "Moderate", False),
            ("heavy_snow", 0, "No Travel", False),
            ("snow_exactly_3_0", 0, "No Travel", False),
            ("snow_just_below_3_0", 0, "Severe", False),
        ]
        for name, load, level, overridden in cases:
            with self.subTest(fixture=name, load=load):
                data = self.plan([straight_route(0, 2)], lambda lat, lon: name, load_lb=load)
                route = data["routes"][0]
                self.assertEqual({c["level"]["label"] for c in route["checkpoints"]}, {level})
                self.assertEqual(any(c["overrides"] for c in route["checkpoints"]), overridden)
                self.assertEqual(route["summary"]["not_recommended"], level == "No Travel")

    def test_no_travel_route_loses_to_slower_severe_route(self):
        # North: No Travel (wind 50 with 35,000 lb). South: snow just under 3.0, so Severe all the way.
        data = self.plan(
            [straight_route(0.5, 2), straight_route(0, 9)],
            lambda lat, lon: "wind_50" if lat > 42.1 else "snow_just_below_3_0",
        )
        north, south = data["routes"]
        self.assertTrue(north["summary"]["not_recommended"])
        self.assertFalse(south["summary"]["not_recommended"])
        self.assertEqual(data["recommended_index"], 1)
        self.assertFalse(data["all_not_recommended"])

    def test_every_route_not_recommended_warns_and_picks_least_bad(self):
        # Every route has heavy snow near the destination; only the fastest has it all the way.
        data = self.plan(
            [straight_route(0.5, 2), straight_route(0, 5), straight_route(-0.5, 6)],
            lambda lat, lon: "heavy_snow" if lat > 42.1 or lon > -85.7 else "calm",
        )
        self.assertTrue(all(r["summary"]["not_recommended"] for r in data["routes"]))
        self.assertTrue(data["all_not_recommended"])
        self.assertTrue(any("no route is safe" in n for n in data["notices"]))
        best = data["routes"][data["recommended_index"]]
        self.assertEqual(best["rank"], 1)
        self.assertNotEqual(best["index"], 0)
        self.assertEqual(
            best["summary"]["no_travel_miles"], min(r["summary"]["no_travel_miles"] for r in data["routes"])
        )
