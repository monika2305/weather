"""API tests with TomTom and Open-Meteo mocked out."""
from datetime import datetime, timedelta, timezone
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIClient

from routing.clients import openmeteo, tomtom
from routing.clients.openmeteo import HourlyWeather
from routing.clients.tomtom import Place, Route

ORIGIN = Place("Chicago", "Chicago, IL", 41.88, -87.63)
DEST = Place("Somewhere", "Somewhere", 41.88, -85.0)  # ~135 mi due east


def straight_route(lat_offset, travel_hours):
    points = [(41.88 + lat_offset, -87.63 + i * 0.1) for i in range(27)] + [(41.88, -85.0)]
    length_m = 135 * 1609.344
    return Route(length_meters=length_m, travel_seconds=travel_hours * 3600, points=points)


def fake_weather(storm_lat=None):
    """Calm everywhere, except severe wind north of `storm_lat`."""

    def fetch(coords, start, end):
        out = []
        for lat, lon in coords:
            rows = []
            h = start
            while h <= end:
                windy = storm_lat is not None and lat >= storm_lat
                rows.append(HourlyWeather(h, 50.0 if windy else 5.0, 60.0, 0.0, 0.0))
                h += timedelta(hours=1)
            out.append(rows)
        return out

    return fetch


def future(hours=2):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).replace(microsecond=0)


class RoutesApiTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.geo = mock.patch.object(tomtom, "geocode", side_effect=[ORIGIN, DEST])
        self.geo.start()
        self.addCleanup(self.geo.stop)

    def post(self, **overrides):
        body = {
            "origin": "Chicago",
            "destination": "Somewhere",
            "departure": future().isoformat(),
            "load_lb": 35_000,
            "interval_miles": 25,
        }
        body.update(overrides)
        return self.client.post("/api/routes/", body, format="json")

    def test_recommends_route_avoiding_storm(self):
        routes = [straight_route(0.5, 2.0), straight_route(0.0, 2.5), straight_route(0.2, 2.2)]
        with mock.patch.object(tomtom, "truck_routes", return_value=routes), \
             mock.patch.object(openmeteo, "fetch_hourly", side_effect=fake_weather(storm_lat=42.3)):
            resp = self.post()
        self.assertEqual(resp.status_code, 200, resp.content)
        data = resp.json()
        self.assertEqual(len(data["routes"]), 3)
        # Route A crosses the storm: 50 mph with 35,000 lb is No Travel.
        a = data["routes"][0]
        self.assertTrue(a["summary"]["not_recommended"])
        self.assertEqual(a["checkpoints"][0]["level"]["label"], "No Travel")
        self.assertTrue(a["checkpoints"][0]["overrides"])
        # B and C are both calm; C is faster.
        self.assertEqual(data["recommended_index"], 2)
        self.assertEqual(a["summary"]["interval_miles"], 25)
        self.assertFalse(data["all_not_recommended"])
        self.assertEqual(data["notices"], [])

    def test_checkpoints_and_etas(self):
        with mock.patch.object(tomtom, "truck_routes", return_value=[straight_route(0, 2.25)]), \
             mock.patch.object(openmeteo, "fetch_hourly", side_effect=fake_weather()):
            resp = self.post(interval_miles=50)
        data = resp.json()
        cps = data["routes"][0]["checkpoints"]
        self.assertEqual([c["mile"] for c in cps[:2]], [50.0, 100.0])
        # avg speed = 135 mi / 2.25 h = 60 mph, so mile 50 is reached after 50 minutes.
        dep = datetime.fromisoformat(data["departure"].replace("Z", "+00:00"))
        eta = datetime.fromisoformat(cps[0]["eta"].replace("Z", "+00:00"))
        self.assertAlmostEqual((eta - dep).total_seconds(), 50 * 60, delta=1)
        self.assertIn("TomTom returned 1 truck route", data["notices"][0])

    def test_all_routes_no_travel_warns(self):
        with mock.patch.object(tomtom, "truck_routes", return_value=[straight_route(0, 2), straight_route(0.1, 2)]), \
             mock.patch.object(openmeteo, "fetch_hourly", side_effect=fake_weather(storm_lat=0)):
            data = self.post().json()
        self.assertTrue(data["all_not_recommended"])
        self.assertTrue(any("least-bad" in n for n in data["notices"]))

    def test_past_departure_rejected(self):
        resp = self.post(departure=(datetime.now(timezone.utc) - timedelta(hours=2)).isoformat())
        self.assertEqual(resp.status_code, 400)
        self.assertIn("past", resp.json()["error"])

    def test_departure_beyond_forecast_rejected(self):
        resp = self.post(departure=future(hours=24 * 17).isoformat())
        self.assertEqual(resp.status_code, 400)
        self.assertIn("16-day", resp.json()["error"])

    def test_trip_that_ends_beyond_forecast_rejected(self):
        from routing.services import forecast_horizon

        dep = forecast_horizon() - timedelta(hours=1)
        with mock.patch.object(tomtom, "truck_routes", return_value=[straight_route(0, 10)]):
            resp = self.post(departure=dep.isoformat())
        self.assertEqual(resp.status_code, 400)
        self.assertIn("does not fit", resp.json()["error"])

    def test_invalid_interval_and_load(self):
        self.assertEqual(self.post(interval_miles=15).status_code, 400)
        self.assertEqual(self.post(load_lb=-5).status_code, 400)


@override_settings(TOMTOM_API_KEY="test-key")
class ClientParsingTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_openmeteo_adds_showers_to_rain(self):
        payload = [{
            "hourly": {
                "time": [1797292800], "wind_speed_10m": [12.0], "wind_gusts_10m": [20.0],
                "rain": [0.06], "showers": [0.05], "snowfall": [0.2],
            }
        }]
        resp = mock.Mock(status_code=200, json=lambda: payload)
        with mock.patch("routing.clients.openmeteo.requests.post", return_value=resp) as post:
            t = datetime.fromtimestamp(1797292800, tz=timezone.utc)
            rows = openmeteo.fetch_hourly([(41.0, -87.0)], t, t)
        self.assertAlmostEqual(rows[0][0].rain_in_hr, 0.11)
        self.assertEqual(rows[0][0].snow_in_hr, 0.2)
        sent = post.call_args.kwargs["data"]
        self.assertEqual(sent["wind_speed_unit"], "mph")
        self.assertEqual(sent["precipitation_unit"], "inch")

    def test_tomtom_truck_params(self):
        body = {"routes": [{
            "summary": {"lengthInMeters": 1000, "travelTimeInSeconds": 60},
            "legs": [{"points": [{"latitude": 1, "longitude": 2}, {"latitude": 1.01, "longitude": 2}]}],
        }]}
        resp = mock.Mock(status_code=200, json=lambda: body)
        with mock.patch("routing.clients.tomtom.requests.get", return_value=resp) as get:
            routes = tomtom.truck_routes(ORIGIN, DEST, future(), 40_000)
        params = get.call_args.kwargs["params"]
        self.assertEqual(params["travelMode"], "truck")
        self.assertEqual(params["maxAlternatives"], 2)
        self.assertEqual(params["vehicleWeight"], round(40_000 * 0.4536))
        self.assertIn("departAt", params)
        self.assertEqual(len(routes), 1)

    def test_latlon_input_skips_geocoding(self):
        with mock.patch("routing.clients.tomtom.requests.get") as get:
            place = tomtom.geocode("41.5, -87.25")
        get.assert_not_called()
        self.assertEqual((place.lat, place.lon), (41.5, -87.25))
