"""GET /api/heatmap/ with Open-Meteo's HTTP endpoint mocked."""
from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.test import APIClient

from routing.services import forecast_horizon

from .test_api import future
from .weather_mock import mock_open_meteo


class HeatmapApiTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.params = {
            "south": 41, "west": -88, "north": 43, "east": -85,
            "departure": future().isoformat(), "load_lb": 10_000,
        }

    def get(self, **overrides):
        return APIClient().get("/api/heatmap/", {**self.params, **overrides})

    def test_grid_hours_and_levels_from_one_request(self):
        with mock_open_meteo(lambda lat, lon: "wind_50" if lat > 42.5 else "heavy_snow" if lat < 41.5 else "calm") as post:
            resp = self.get()
        self.assertEqual(resp.status_code, 200, resp.content)
        data = resp.json()
        self.assertEqual(post.call_count, 1)
        self.assertEqual(len(data["hours"]), 49)  # +0 h to +48 h inclusive
        self.assertTrue(200 <= len(data["points"]) <= 400)
        self.assertEqual(len(data["points"]), data["grid"]["rows"] * data["grid"]["cols"])
        for p in data["points"]:
            # North: 50 mph wind with a light load is Severe. South: heavy snow is No Travel.
            expected = 3 if p["lat"] > 42.5 else 4 if p["lat"] < 41.5 else 0
            self.assertEqual(p["levels"], [expected] * 49)

    def test_slider_labels_start_at_the_departure_time(self):
        # 10:00 in India is 04:30 UTC. The label must say 04:30, not the 05:00 forecast hour.
        departure = future(hours=24).replace(hour=4, minute=30, second=0)
        with mock_open_meteo(lambda lat, lon: "calm"):
            hours = self.get(departure=departure.isoformat()).json()["hours"]
        self.assertEqual(hours, [
            (departure + timedelta(hours=i)).isoformat().replace("+00:00", "Z") for i in range(49)
        ])

    def test_grid_is_padded_around_the_bbox(self):
        with mock_open_meteo(lambda lat, lon: "calm"):
            points = self.get().json()["points"]
        self.assertLess(min(p["lat"] for p in points), 41)
        self.assertGreater(max(p["lat"] for p in points), 43)
        self.assertLess(min(p["lon"] for p in points), -88)
        self.assertGreater(max(p["lon"] for p in points), -85)

    def test_second_call_is_served_from_cache(self):
        with mock_open_meteo(lambda lat, lon: "heavy_rain") as post:
            first, second = self.get().json(), self.get().json()
            # The forecast is cached, not the risk: another load reuses it but is classified afresh.
            self.get(load_lb=45_000)
        self.assertEqual(post.call_count, 1)
        self.assertEqual(first, second)

    def test_another_departure_on_the_same_days_reuses_the_forecast(self):
        ten_am = future(hours=48).replace(hour=10, minute=0, second=0, microsecond=0)
        with mock_open_meteo(lambda lat, lon: "calm") as post:
            first = self.get(departure=ten_am.isoformat()).json()
            second = self.get(departure=(ten_am + timedelta(hours=5)).isoformat()).json()
        self.assertEqual(post.call_count, 1)
        # Each response still has its own 49 hours, all with a forecast.
        self.assertNotEqual(first["hours"], second["hours"])
        for data in (first, second):
            self.assertEqual(len(data["hours"]), 49)
            self.assertEqual(data["points"][0]["levels"], [0] * 49)

    def test_load_rules_apply(self):
        with mock_open_meteo(lambda lat, lon: "wind_50"):
            point = self.get(load_lb=35_000).json()["points"][0]
        self.assertEqual(set(point["levels"]), {4})

    def test_hours_stop_at_the_end_of_the_forecast(self):
        with mock_open_meteo(lambda lat, lon: "calm"):
            data = self.get(departure=(forecast_horizon() - timedelta(hours=10)).isoformat()).json()
        self.assertEqual(len(data["hours"]), 11)

    def test_invalid_requests(self):
        self.assertEqual(self.get(south=44).status_code, 400)
        self.assertEqual(self.get(load_lb="").status_code, 400)
        self.assertEqual(self.get(departure=future(hours=-3).isoformat()).status_code, 400)
        self.assertEqual(APIClient().post("/api/heatmap/", self.params, format="json").status_code, 405)

    def test_rate_limit_errors_are_readable(self):
        for reason, expected in [
            ("Daily API request limit exceeded. Please try again tomorrow.", "try again tomorrow"),
            ("Hourly API request limit exceeded. Please try again in the next hour.", "in the next hour"),
            ("Minutely API request limit exceeded. Please try again in one minute.", "wait a minute"),
        ]:
            reply = mock.Mock(status_code=429, text='{"reason":"%s","error":true}' % reason)
            with mock.patch("routing.clients.openmeteo.requests.post", return_value=reply):
                resp = self.get()
            self.assertEqual(resp.status_code, 502)
            self.assertIn(expected, resp.json()["error"])
            self.assertNotIn("{", resp.json()["error"])

    def test_upstream_failure_is_a_502(self):
        with mock.patch("routing.clients.openmeteo.requests.post", return_value=mock.Mock(status_code=500, text="down")):
            resp = self.get()
        self.assertEqual(resp.status_code, 502)
        self.assertIn("Open-Meteo", resp.json()["error"])
