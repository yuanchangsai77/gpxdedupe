"""Independent gold values for the supplied Java metric formulas/defaults."""
import copy
import math
import unittest

from route_semantics.business_metrics import length, vertical_delta


class BusinessDistanceTests(unittest.TestCase):
    def test_empty_singleton_and_identical_coordinates(self):
        self.assertEqual(length([]), 0)
        self.assertEqual(length([[104, 30]]), 0)
        self.assertEqual(length([[104, 30], [104, 30], [104, 30]]), 0)

    def test_equatorial_degree_and_multiple_leg_java_gold(self):
        # pi / 180 * 6371009, calculated independently from DistanceCalc.java.
        degree_m = 111195.08372419141
        self.assertAlmostEqual(length([[0, 0], [1, 0]]), degree_m, places=7)
        self.assertAlmostEqual(length([[0, 0], [1, 0], [2, 0]]), 2 * degree_m, places=7)
        self.assertAlmostEqual(length([[104, 30], [104.001, 30], [104, 30]]),
                               192.5955345615636, places=6)

    def test_antimeridian_takes_short_spherical_arc(self):
        expected = 222390.16744838282  # two equatorial degrees
        for points in ([[179, 0], [-179, 0]], [[-179, 0], [179, 0]]):
            with self.subTest(points=points):
                self.assertAlmostEqual(length(points), expected, places=6)
        self.assertAlmostEqual(length([[180, 30], [-180, 30]]), 0, places=6)

    def test_near_antipodal_roundoff_clamps_haversine(self):
        # This pair gives h=1.0000000000000002 with the literal Java expression
        # on the reference Python runtime; sqrt/asin without clamping fails.
        distance = length([[0, -87], [180, 86.999999999]])
        self.assertTrue(math.isfinite(distance))
        self.assertAlmostEqual(distance, 20015115.070354454, places=5)
        self.assertAlmostEqual(length([[0, 0], [180, 0]]),
                               20015115.070354454, places=5)

    def test_xy_order_height_ignored_and_input_not_mutated(self):
        points = [[104, 30, 100], [104.001, 30, -10000], [104, 30, 200]]
        before = copy.deepcopy(points)
        self.assertAlmostEqual(length(points), 192.5955345615636, places=6)
        self.assertEqual(points, before)
        self.assertAlmostEqual(length(tuple(tuple(p[:2]) for p in points)),
                               192.5955345615636, places=6)

    def test_invalid_coordinates_rejected_even_in_singleton(self):
        for invalid in ([181, 0], [-181, 0], [0, 91], [0, -91],
                        [math.nan, 0], [0, math.inf], [-math.inf, 0],
                        [True, 0], [0, False], ["1", 0], [0, None],
                        [10**1000, 0], [], [0], None, "xy"):
            for points in ([invalid], [[0, 0], invalid]):
                with self.subTest(points=points):
                    with self.assertRaises((TypeError, ValueError)):
                        length(points)


class BusinessVerticalDeltaTests(unittest.TestCase):
    def assert_delta(self, altitudes, ascent, descent):
        actual_ascent, actual_descent = vertical_delta(altitudes)
        self.assertAlmostEqual(actual_ascent, ascent)
        self.assertAlmostEqual(actual_descent, descent)

    def test_empty_singleton_and_flat(self):
        for altitudes in ([], [0], [123.4], [100] * 20, [0] * 20, [-20] * 20):
            with self.subTest(altitudes=altitudes):
                self.assert_delta(altitudes, 0, 0)

    def test_java_gold_default_filter_and_threshold(self):
        # Literal AscentCalc defaults, not sums of raw adjacent height changes.
        cases = (
            ([100, 110, 105], 0, 0),
            ([100, 120], 6, 0),
            ([200, 220, 210], 7.2, 0),
            ([100, 130, 120], 12.3, 0),
            ([0, 20, 10], 7.2, 0),
            ([0, 100, 100, 0, 0, 100], 73.503, 26.01),
            ([0, 20, 0, 0, -20, -20, 10, 20], 18.567294, 14.7594),
        )
        for altitudes, ascent, descent in cases:
            with self.subTest(altitudes=altitudes):
                self.assert_delta(altitudes, ascent, descent)

    def test_threshold_strictly_greater_than_five_metres_both_directions(self):
        boundary = 50 / 3
        self.assertEqual(boundary * .3, 5.0)
        self.assert_delta([0, boundary], 0, 0)
        self.assert_delta([0, -boundary], 0, 0)
        self.assert_delta([0, math.nextafter(boundary, 0)], 0, 0)
        just_over = math.nextafter(boundary, math.inf)
        ascent, descent = vertical_delta([0, just_over])
        self.assertGreater(ascent, 5)
        self.assertEqual(descent, 0)
        ascent, descent = vertical_delta([0, -just_over])
        self.assertEqual(ascent, 0)
        self.assertGreater(descent, 5)

    def test_active_trend_accepts_subthreshold_steps(self):
        # Filtered 0 -> 6 -> 10.2: the second delta is only 4.2 m.
        self.assert_delta([0, 20, 20], 10.2, 0)
        self.assert_delta([0, -20, -20], 0, 10.2)

    def test_trend_reversal_uses_threshold_before_switching(self):
        # EMA 0, 6, 4.2, 2.94: a partial reversal is not yet a descent.
        self.assert_delta([0, 20, 0, 0], 6, 0)
        # Next EMA -3.942 crosses -5 from last accepted 6, then continues down.
        self.assert_delta([0, 20, 0, 0, -20, -20], 6, 14.7594)
        self.assert_delta([0, -20, 0, 0, 20, 20], 14.7594, 6)

    def test_unaccepted_tail_never_flushed_or_corrected_to_raw_endpoint(self):
        self.assert_delta([0, 10], 0, 0)  # filtered endpoint 3, raw gain 10
        self.assert_delta([0, 20, 0], 6, 0)  # downward filtered tail 1.8 ignored
        self.assert_delta([0, -20, 0], 0, 6)
        self.assert_delta([0, 20, 19], 9.9, 0)  # no raw endpoint compensation

    def test_each_call_resets_filter_accepted_height_and_trend(self):
        self.assert_delta([0, 20], 6, 0)
        self.assert_delta([0, 10], 0, 0)
        self.assert_delta([1000, 1010], 0, 0)
        self.assert_delta([0, -10], 0, 0)
        self.assert_delta([0, 20], 6, 0)

    def test_altitudes_not_mutated(self):
        altitudes = [0, 20, 0, 0, -20, -20, 10, 20]
        before = list(altitudes)
        self.assert_delta(altitudes, 18.567294, 14.7594)
        self.assertEqual(altitudes, before)
        self.assert_delta(tuple(altitudes), 18.567294, 14.7594)

    def test_invalid_altitudes_rejected_including_singleton(self):
        for invalid in (None, True, False, "1", math.nan, math.inf, -math.inf,
                        10**1000, [], {}):
            for altitudes in ([invalid], [0, invalid]):
                with self.subTest(altitudes=altitudes):
                    with self.assertRaises((TypeError, ValueError)):
                        vertical_delta(altitudes)

    def test_finite_arithmetic_overflow_returns_nan_pair(self):
        for altitudes in ([-1.79e308, 1.79e308, 1.79e308],
                          [1.79e308, -1.79e308, -1.79e308],
                          [-1.79e308] + [1.79e308] * 6 + [-1.79e308]):
            with self.subTest(altitudes=altitudes):
                self.assertTrue(all(math.isfinite(value) for value in altitudes))
                ascent, descent = vertical_delta(altitudes)
                self.assertTrue(math.isnan(ascent))
                self.assertTrue(math.isnan(descent))

    def test_extreme_finite_inputs_not_rejected_just_for_raw_delta_overflow(self):
        # Raw +/-1e308 subtraction overflows, but the actual EMA remains finite.
        ascent, descent = vertical_delta([-1e308, 1e308, 0])
        self.assertTrue(math.isfinite(ascent))
        self.assertAlmostEqual(ascent / 1e307, 7.2)
        self.assertEqual(descent, 0)


if __name__ == "__main__":
    unittest.main()
