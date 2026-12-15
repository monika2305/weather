from unittest import TestCase

from routing.ranking import recommend, summarize
from routing.risk import Level

L, M, H, S, N = Level.LOW, Level.MODERATE, Level.HIGH, Level.SEVERE, Level.NO_TRAVEL


def route(levels, travel_seconds=3600, segment=10.0):
    return summarize([(lvl, segment) for lvl in levels], travel_seconds)


class SummaryTests(TestCase):
    def test_miles_per_level_and_weighted_average(self):
        s = summarize([(S, 10), (H, 10), (L, 5)], 100)
        self.assertEqual(s.severe_miles, 10)
        self.assertEqual(s.high_miles, 10)
        self.assertEqual(s.low_miles, 5)
        self.assertAlmostEqual(s.avg_risk, (3 * 10 + 2 * 10) / 25)

    def test_no_travel_marks_not_recommended(self):
        self.assertTrue(route([L, N]).not_recommended)
        self.assertFalse(route([S, S]).not_recommended)


class RecommendTests(TestCase):
    def test_no_travel_miles_beat_everything(self):
        a = route([N, L, L], travel_seconds=100)
        b = route([S, S, S], travel_seconds=9999)
        self.assertEqual(recommend([a, b]).recommended, 1)

    def test_fewest_severe_miles(self):
        a = route([S, L, L])
        b = route([H, H, H])
        self.assertEqual(recommend([a, b]).recommended, 1)

    def test_fewest_high_miles_when_severe_ties(self):
        a = route([S, H, L])
        b = route([S, M, M])
        self.assertEqual(recommend([a, b]).recommended, 1)

    def test_lowest_average_risk_when_high_ties(self):
        a = route([H, M, M])
        b = route([H, L, L])
        self.assertEqual(recommend([a, b]).recommended, 1)

    def test_shortest_time_when_all_risk_ties(self):
        a = route([M, L], travel_seconds=5000)
        b = route([M, L], travel_seconds=4000)
        self.assertEqual(recommend([a, b]).recommended, 1)

    def test_float_noise_does_not_decide(self):
        a = summarize([(S, 9.9999999)], 5000)
        b = summarize([(S, 10.0)], 4000)
        self.assertEqual(recommend([a, b]).recommended, 1)

    def test_full_order(self):
        routes = [route([S]), route([L]), route([N])]
        self.assertEqual(recommend(routes).order, [1, 0, 2])

    def test_all_not_recommended_picks_least_bad(self):
        a = route([N, N, L])
        b = route([N, L, L])
        rec = recommend([a, b])
        self.assertTrue(rec.all_not_recommended)
        self.assertEqual(rec.recommended, 1)

    def test_single_route(self):
        rec = recommend([route([L])])
        self.assertEqual(rec.recommended, 0)
        self.assertFalse(rec.all_not_recommended)

    def test_empty_rejected(self):
        with self.assertRaises(ValueError):
            recommend([])
