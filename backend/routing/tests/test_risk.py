"""Every threshold boundary and every load override."""
from unittest import TestCase

from routing.risk import Level, assess, classify_rain, classify_snow, classify_wind

L, M, H, S, N = Level.LOW, Level.MODERATE, Level.HIGH, Level.SEVERE, Level.NO_TRAVEL


class ThresholdTestMixin:
    classify = None
    cases: list = []

    def test_boundaries(self):
        for value, expected in self.cases:
            with self.subTest(value=value):
                self.assertEqual(type(self).classify(value), expected)

    def test_negative_rejected(self):
        with self.assertRaises(ValueError):
            type(self).classify(-0.01)

    def test_none_rejected(self):
        with self.assertRaises(ValueError):
            type(self).classify(None)


class WindThresholdTests(ThresholdTestMixin, TestCase):
    classify = staticmethod(classify_wind)
    cases = [
        (0, L), (24.99, L),
        (25, M), (34.5, M), (34.99, M),
        (35, H), (44.99, H),
        (45, S), (54.5, S), (54.99, S),
        (55, N), (120, N),
    ]


class RainThresholdTests(ThresholdTestMixin, TestCase):
    classify = staticmethod(classify_rain)
    cases = [
        (0, L), (0.099, L),
        (0.10, M), (0.249, M),
        (0.25, H), (0.499, H),
        (0.50, S), (0.999, S),
        (1.00, N), (1.01, N), (3.0, N),
    ]


class SnowThresholdTests(ThresholdTestMixin, TestCase):
    classify = staticmethod(classify_snow)
    cases = [
        (0, L), (0.49, L),
        (0.5, M), (0.99, M),
        (1.0, H), (1.99, H),
        (2.0, S), (2.99, S),
        (3.0, N), (3.01, N), (6.0, N),
    ]


class LoadOverrideTests(TestCase):
    def wind_level(self, wind, load):
        return assess(wind, 0, 0, load).wind

    def test_wind_55_no_travel_for_any_load(self):
        for load in (0, 1, 30_000, 40_000, 80_000):
            with self.subTest(load=load):
                self.assertEqual(self.wind_level(55, load), N)

    def test_wind_45_to_54_heavy_load_no_travel(self):
        for wind in (45, 50, 54.99):
            with self.subTest(wind=wind):
                self.assertEqual(self.wind_level(wind, 30_001), N)
                self.assertEqual(self.wind_level(wind, 30_000), S)  # not > 30,000
                self.assertEqual(self.wind_level(wind, 0), S)

    def test_wind_35_to_44_heavy_load_severe(self):
        for wind in (35, 40, 44.99):
            with self.subTest(wind=wind):
                self.assertEqual(self.wind_level(wind, 40_001), S)
                self.assertEqual(self.wind_level(wind, 40_000), H)  # not > 40,000
                self.assertEqual(self.wind_level(wind, 0), H)

    def test_wind_35_to_44_between_30k_and_40k_not_overridden(self):
        self.assertEqual(self.wind_level(40, 35_000), H)

    def test_no_override_below_35_mph(self):
        self.assertEqual(self.wind_level(34.99, 80_000), M)
        self.assertEqual(self.wind_level(24.99, 80_000), L)

    def test_override_band_edges(self):
        # 44.99 is in the 35–44 band (Severe for >40k), 45 is in the 45–54 band.
        self.assertEqual(self.wind_level(44.99, 35_000), H)
        self.assertEqual(self.wind_level(45, 35_000), N)

    def test_override_reason_recorded(self):
        a = assess(40, 0, 0, 45_000)
        self.assertEqual(a.wind_threshold, H)
        self.assertEqual(a.wind, S)
        self.assertEqual(len(a.overrides), 1)
        self.assertEqual(assess(40, 0, 0, 10_000).overrides, [])

    def test_override_keeps_worse_level(self):
        # Overrides never lower a level: rain No Travel survives a Severe wind override.
        a = assess(40, 1.5, 0, 45_000)
        self.assertEqual(a.wind, S)
        self.assertEqual(a.overall, N)

    def test_negative_load_rejected(self):
        with self.assertRaises(ValueError):
            assess(10, 0, 0, -1)


class OverallLevelTests(TestCase):
    def test_overall_is_worst_of_three(self):
        self.assertEqual(assess(10, 0, 0, 0).overall, L)
        self.assertEqual(assess(30, 0.3, 0, 0).overall, H)
        self.assertEqual(assess(30, 0.05, 2.5, 0).overall, S)
        self.assertEqual(assess(0, 0, 3.0, 0).overall, N)

    def test_components_reported(self):
        a = assess(26, 0.12, 1.2, 0)
        self.assertEqual((a.wind, a.rain, a.snow, a.overall), (M, M, H, H))
