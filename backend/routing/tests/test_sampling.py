from datetime import datetime, timedelta, timezone
from unittest import TestCase

from routing.sampling import (
    average_speed_mph,
    eta_at,
    haversine_miles,
    nearest_hour,
    sample_checkpoints,
)

# Along the equator one degree of longitude is ~69.09 miles.
MILES_PER_DEG = haversine_miles((0, 0), (0, 1))


class SampleCheckpointTests(TestCase):
    def test_interval_plus_destination(self):
        line = [(0, 0), (0, 1)]  # ~69.09 mi
        cps = sample_checkpoints(line, 25)
        self.assertEqual([round(c.mile) for c in cps], [25, 50, round(MILES_PER_DEG)])
        self.assertEqual(cps[-1].lat, 0)
        self.assertEqual(cps[-1].lon, 1)

    def test_segments_sum_to_route_length(self):
        line = [(0, 0), (0, 0.3), (0.2, 0.7), (0.2, 2.0)]
        for interval in (10, 25, 50):
            with self.subTest(interval=interval):
                cps = sample_checkpoints(line, interval)
                total = sum(haversine_miles(a, b) for a, b in zip(line, line[1:]))
                self.assertAlmostEqual(sum(c.segment_miles for c in cps), total, places=6)
                for c in cps[:-1]:
                    self.assertAlmostEqual(c.segment_miles, interval)

    def test_checkpoint_interpolated_on_segment(self):
        cps = sample_checkpoints([(0, 0), (0, 1)], 10)
        self.assertAlmostEqual(cps[0].lon, 10 / MILES_PER_DEG, places=6)

    def test_short_route_gets_destination_only(self):
        cps = sample_checkpoints([(0, 0), (0, 0.05)], 10)
        self.assertEqual(len(cps), 1)
        self.assertAlmostEqual(cps[0].segment_miles, 0.05 * MILES_PER_DEG, places=6)

    def test_multiple_marks_in_one_long_segment(self):
        cps = sample_checkpoints([(0, 0), (0, 2)], 10)
        self.assertEqual(len(cps), 14)  # 13 marks + destination (~138.2 mi)

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            sample_checkpoints([(0, 0)], 10)
        with self.assertRaises(ValueError):
            sample_checkpoints([(0, 0), (0, 1)], 0)


class TimingTests(TestCase):
    def test_average_speed(self):
        self.assertAlmostEqual(average_speed_mph(1609.344 * 120, 2 * 3600), 60)

    def test_eta(self):
        dep = datetime(2026, 12, 15, 8, 0, tzinfo=timezone.utc)
        self.assertEqual(eta_at(dep, 90, 60), dep + timedelta(minutes=90))

    def test_nearest_hour(self):
        base = datetime(2026, 12, 15, 8, 0, tzinfo=timezone.utc)
        self.assertEqual(nearest_hour(base + timedelta(minutes=29, seconds=59)), base)
        self.assertEqual(nearest_hour(base + timedelta(minutes=30)), base + timedelta(hours=1))
