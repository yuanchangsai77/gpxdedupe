import copy
import json
import math
import unittest

from route_semantics.business_routes import VERSION, build_record


# DistanceCalc.java, R=6371009: two 0.001-degree longitude legs at 30 N.
FIXTURE_DISTANCE_M = 192.5955345615636


def fixture():
    return {
        "name": "route", "mystery": {"untouched": [1, 2]}, "distance": 999,
        "segments": [{"label": "first", "extra": {"a": True}, "routePoints": [
            {"longitude": 104, "latitude": 30, "altitude": 100,
             "timestamp": "2026-01-01T00:00:00Z", "sensor": {"hr": 120}},
            {"longitude": 104.001, "latitude": 30, "altitude": 110,
             "timestamp": "2026-01-01T00:01:00+00:00", "sensor": {"hr": 125}},
            {"longitude": 104, "latitude": 30, "altitude": 105,
             "timestamp": "2026-01-01T00:02:00Z", "sensor": {"hr": 130}},
        ]}],
    }


def xy(source):
    return [[[p["longitude"], p["latitude"]] for p in s.get("routePoints", [])]
            for s in source["segments"] if len(s.get("routePoints", [])) >= 2]


class BusinessRoutesTests(unittest.TestCase):
    def test_original_lossless_unknowns_and_metrics(self):
        source = fixture()
        before = copy.deepcopy(source)
        result = build_record(source, xy(source), "original")
        self.assertEqual(source, before)
        self.assertEqual(VERSION, "business-routes-2")
        self.assertEqual({k: v for k, v in result.items() if k != "route_metrics"}, source)
        metrics = result["route_metrics"]
        # EMA: 100 -> 103 -> 103.6; neither delta exceeds the 5 m threshold.
        self.assertEqual(metrics["elevation_gain_m"], 0)
        self.assertEqual(metrics["elevation_loss_m"], 0)
        self.assertEqual(metrics["total_duration_s"], 120)
        self.assertAlmostEqual(metrics["total_distance_m"], FIXTURE_DISTANCE_M, places=6)
        self.assertAlmostEqual(metrics["average_speed_mps"], FIXTURE_DISTANCE_M / 120)
        self.assertTrue(all(metrics["completeness"].values()))
        self.assertEqual(result["distance"], 999)
        self.assertFalse(metrics["field_sync"]["unknown_statistics_synchronized"])
        self.assertIn("calculation_policy", metrics)
        result["segments"][0]["routePoints"][0]["sensor"]["hr"] = 0
        result["mystery"]["untouched"].append(3)
        self.assertEqual(source, before)

    def test_rebuilt_unmatched_points_null_not_nearest_even_at_shared_xy(self):
        source = fixture()
        part = [[104, 30], [104.0005, 30], [104.001, 30], [104, 30]]
        result = build_record(source, [part], "rebuilt")
        for p, coordinate in zip(result["segments"][0]["routePoints"], part):
            self.assertEqual(set(p), set(source["segments"][0]["routePoints"][0]))
            self.assertEqual([p["longitude"], p["latitude"]], coordinate)
            for key in ("timestamp", "sensor", "altitude"):
                self.assertIsNone(p[key])
        self.assertEqual(result["segments"][0]["extra"], {"a": True})
        metrics = result["route_metrics"]
        self.assertIsNone(metrics["elevation_gain_m"])
        self.assertIsNone(metrics["elevation_loss_m"])
        self.assertEqual(metrics["total_duration_s"], 120)
        self.assertTrue(metrics["point_attributes"][0]["missing_point_attributes"])
        self.assertIn("missing_final_elevation", metrics["unavailable_reasons"].values())

    def test_rebuilt_exact_order_retains_repeated_position_observations(self):
        source = fixture()
        result = build_record(source, xy(source), "rebuilt")
        self.assertEqual(result["segments"], source["segments"])
        self.assertEqual(result["route_metrics"]["point_attributes"][0]["policy"],
                         "exact_ordered_passthrough")

    def test_final_xyz_updates_height_aliases_and_adds_canonical_altitude(self):
        source = fixture()
        source["segments"][0]["routePoints"][0]["ele"] = 100
        part = [[104, 30, 200], [104.0005, 30, 220], [104, 30, 210]]
        result = build_record(source, [part], "rebuilt")
        self.assertEqual(result["segments"][0]["routePoints"][0]["ele"], 200)
        # Java EMA accepts 206, then 207.2 without a new threshold crossing.
        self.assertAlmostEqual(result["route_metrics"]["elevation_gain_m"], 7.2)
        self.assertEqual(result["route_metrics"]["elevation_loss_m"], 0)
        for p in source["segments"][0]["routePoints"]:
            p.pop("altitude")
            p.pop("ele", None)
        result = build_record(source, [part], "rebuilt")
        self.assertEqual([p["altitude"] for p in result["segments"][0]["routePoints"]],
                         [200, 220, 210])

    def test_original_updates_available_final_z_but_preserves_other_point_fields(self):
        source = fixture()
        part = [p + [height] for p, height in zip(xy(source)[0], (0, 0, 0))]
        result = build_record(source, [part], "original")
        self.assertEqual(result["route_metrics"]["elevation_gain_m"], 0)
        self.assertEqual(result["segments"][0]["routePoints"][0]["altitude"], 0)
        self.assertEqual(result["segments"][0]["routePoints"][0]["sensor"], {"hr": 120})

    def test_multipart_no_distance_elevation_or_time_across_gaps(self):
        source = fixture()
        second = copy.deepcopy(source["segments"][0])
        for i, p in enumerate(second["routePoints"]):
            p["longitude"] += 10
            p["altitude"] += 1000
            p["timestamp"] = f"2026-02-01T00:0{i}:00Z"
        source["segments"].extend([{"ignored": "empty"},
                                   {"routePoints": [{"arbitrary": "single"}]}, second])
        parts = xy(source)
        result = build_record(source, parts, "original")
        self.assertEqual(result["segments"], source["segments"])
        metrics = result["route_metrics"]
        self.assertAlmostEqual(metrics["total_distance_m"], 2 * FIXTURE_DISTANCE_M, places=6)
        self.assertEqual(metrics["elevation_gain_m"], 0)
        self.assertEqual(metrics["elevation_loss_m"], 0)
        self.assertEqual(metrics["total_duration_s"], 240)
        self.assertEqual(metrics["excluded_source_segment_indices"], [1, 2])
        self.assertEqual([p["segment_index"] for p in metrics["point_attributes"]], [0, 3])

    def test_multipart_resets_filter_and_trend_not_only_gap_connections(self):
        source = fixture()
        first = source["segments"][0]
        first["routePoints"] = first["routePoints"][:2]
        for point, altitude in zip(first["routePoints"], (0, 20)):
            point["altitude"] = altitude
        second = copy.deepcopy(first)
        for point, altitude in zip(second["routePoints"], (0, 10)):
            point["altitude"] = altitude
            point["longitude"] += 10
        source["segments"].append(second)
        before = copy.deepcopy(source)
        parts = xy(source)
        metrics = build_record(source, parts, "original")["route_metrics"]
        # First part accepts 6 m; fresh second part filters 0 -> 3, below 5 m.
        # Carrying either filter or ascent state into part two changes this.
        self.assertEqual(metrics["elevation_gain_m"], 6)
        self.assertEqual(metrics["elevation_loss_m"], 0)
        self.assertAlmostEqual(metrics["total_distance_m"], FIXTURE_DISTANCE_M, places=6)
        self.assertEqual(metrics["total_duration_s"], 120)
        self.assertEqual(source, before)
        self.assertEqual(parts, xy(source))

    def test_missing_or_nonfinite_source_height_never_becomes_zero(self):
        for missing in (None, True, "110", math.nan, math.inf, -math.inf):
            with self.subTest(missing=missing):
                source = fixture()
                source["segments"][0]["routePoints"][1]["altitude"] = missing
                metrics = build_record(source, xy(source), "original")["route_metrics"]
                self.assertIsNone(metrics["elevation_gain_m"])
                self.assertIsNone(metrics["elevation_loss_m"])
                self.assertFalse(metrics["completeness"]["elevation_gain_m"])

    def test_source_height_aliases_and_literal_null_final_z(self):
        source = fixture()
        for p in source["segments"][0]["routePoints"]:
            p["ele"] = p.pop("altitude")
        parts = [[p + [None] for p in xy(source)[0]]]
        result = build_record(source, parts, "original")
        self.assertEqual(result["segments"], source["segments"])
        self.assertEqual(result["route_metrics"]["elevation_gain_m"], 0)

    def test_timestamp_invalid_missing_numeric_naive_reversed(self):
        for stamp in (None, 1700000000, "2026-01-01T00:01:00", "not-a-time",
                      "2026-13-01T00:01:00Z", "2025-12-31T23:59:00Z",
                      "2026-01-01T00:03:00Z", True, "2026-01-01"):
            with self.subTest(stamp=stamp):
                source = fixture()
                source["segments"][0]["routePoints"][1]["timestamp"] = stamp
                metrics = build_record(source, xy(source), "original")["route_metrics"]
                self.assertIsNone(metrics["total_duration_s"])
                self.assertIsNone(metrics["average_speed_mps"])
                self.assertIn("total_duration_s", metrics["unavailable_reasons"])
        source = fixture()
        del source["segments"][0]["routePoints"][1]["timestamp"]
        self.assertIsNone(build_record(source, xy(source), "original")
                          ["route_metrics"]["total_duration_s"])

    def test_timezone_offsets_are_compared_as_instants_and_zero_duration(self):
        source = fixture()
        source["segments"][0]["routePoints"][1]["timestamp"] = "2026-01-01T01:01:00+01:00"
        self.assertEqual(build_record(source, xy(source), "original")
                         ["route_metrics"]["total_duration_s"], 120)
        for point in source["segments"][0]["routePoints"]:
            point["timestamp"] = "2026-01-01T00:00:00Z"
        metrics = build_record(source, xy(source), "original")["route_metrics"]
        self.assertEqual(metrics["total_duration_s"], 0)
        self.assertIsNone(metrics["average_speed_mps"])
        self.assertEqual(metrics["unavailable_reasons"]["average_speed_mps"], "zero_duration")

    def test_all_supported_duration_units_and_authoritative_mapping(self):
        for unit, value in (("s", 120), ("ms", 120000), ("min", 2), ("h", 1 / 30)):
            with self.subTest(unit=unit):
                source = fixture()
                source["stats"] = {"time": value, "other": "kept"}
                for p in source["segments"][0]["routePoints"]:
                    p["timestamp"] = None
                mapping = {"total_duration_s": {"path": "stats.time", "unit": unit}}
                result = build_record(source, xy(source), "original", mapping)
                self.assertAlmostEqual(result["route_metrics"]["total_duration_s"], 120)
                self.assertAlmostEqual(result["stats"]["time"], value)
                self.assertEqual(result["stats"]["other"], "kept")

    def test_invalid_mapped_duration_does_not_fallback_to_valid_timestamps(self):
        mapping = {"total_duration_s": {"path": "stats.time", "unit": "s"}}
        for value in (None, -1, "120", True, math.nan, math.inf, 10**1000):
            with self.subTest(value=str(value)[:30]):
                source = fixture()
                source["stats"] = {"time": value}
                result = build_record(source, xy(source), "original", mapping)
                self.assertIsNone(result["route_metrics"]["total_duration_s"])
                self.assertIsNone(result["stats"]["time"])
                self.assertIn("mapped_duration", result["route_metrics"]
                              ["unavailable_reasons"]["total_duration_s"])
        source = fixture()
        result = build_record(source, xy(source), "original", mapping)
        self.assertIsNone(result["stats"]["time"])
        self.assertEqual(result["route_metrics"]["unavailable_reasons"]["total_duration_s"],
                         "mapped_duration_missing")
        source["stats"] = {"time": 0}
        metrics = build_record(source, xy(source), "original", mapping)["route_metrics"]
        self.assertEqual(metrics["total_duration_s"], 0)
        self.assertIsNone(metrics["average_speed_mps"])

    def test_output_units_mapping_creates_only_explicit_paths(self):
        source = fixture()
        # Keep both mapped ascent and descent nonzero with the Java filter.
        for point, altitude in zip(source["segments"][0]["routePoints"], (100, 200, 0)):
            point["altitude"] = altitude
        source["stats"] = {"other": "metadata"}
        mapping = {
            "total_distance_m": {"path": "stats.km", "unit": "km"},
            "elevation_gain_m": {"path": "stats.up", "unit": "km"},
            "elevation_loss_m": {"path": "stats.down", "unit": "m"},
            "average_speed_mps": {"path": "nested.stats.speed", "unit": "km/h"},
        }
        result = build_record(source, xy(source), "original", mapping)
        metrics = result["route_metrics"]
        self.assertAlmostEqual(result["stats"]["km"], FIXTURE_DISTANCE_M / 1000)
        self.assertAlmostEqual(result["stats"]["up"], .03)
        self.assertAlmostEqual(result["stats"]["down"], 39)
        self.assertAlmostEqual(result["nested"]["stats"]["speed"], metrics["average_speed_mps"] * 3.6)
        self.assertEqual(result["stats"]["other"], "metadata")
        self.assertEqual(result["distance"], 999)
        for metric, unit in (("total_distance_m", "m"), ("elevation_gain_m", "m"),
                             ("elevation_loss_m", "km"), ("average_speed_mps", "m/s")):
            result = build_record(source, xy(source), "original",
                                  {metric: {"path": "new", "unit": unit}})
            factor = 1000 if unit == "km" else 1
            self.assertAlmostEqual(result["new"], result["route_metrics"][metric] / factor)

    def test_mapping_missing_computed_value_writes_null(self):
        source = fixture()
        source["segments"][0]["routePoints"][1].pop("altitude")
        result = build_record(source, xy(source), "original", {
            "elevation_gain_m": {"path": "gain", "unit": "m"}})
        self.assertIsNone(result["gain"])
        json.dumps(result, allow_nan=False)

    def test_mapping_validation_and_field_conflicts(self):
        source = fixture()
        bad = [[], True, {"other": {"path": "x", "unit": "m"}},
               {"total_distance_m": None}, {"total_distance_m": {"path": "x"}},
               {"total_distance_m": {"path": "x", "unit": "m", "extra": 1}}]
        for path in (None, 1, "", ".x", "x.", "x..y", "x. y", "route_metrics.a",
                     "segments.x", "name.distance", "mystery", "mystery.untouched"):
            bad.append({"total_distance_m": {"path": path, "unit": "m"}})
        for unit in (None, 1, [], "s", "KM", "feet"):
            bad.append({"total_distance_m": {"path": "x", "unit": unit}})
        for metric in ("elevation_gain_m", "elevation_loss_m", "total_duration_s",
                       "average_speed_mps"):
            bad.append({metric: {"path": "x", "unit": "km/h" if metric != "average_speed_mps" else "km"}})
        for a, b in (("x", "x"), ("x", "x.y"), ("x.y", "x")):
            bad.append({"total_distance_m": {"path": a, "unit": "m"},
                        "elevation_gain_m": {"path": b, "unit": "m"}})
        for mapping in bad:
            with self.subTest(mapping=mapping):
                with self.assertRaises((TypeError, ValueError)):
                    build_record(source, xy(source), "original", mapping)
        for conflict in (None, {}, 1):
            source = fixture()
            source["route_metrics"] = conflict
            with self.assertRaisesRegex(ValueError, "route_metrics"):
                build_record(source, xy(source), "original")

    def test_geometry_and_source_validation(self):
        source = fixture()
        for parts in ([], [xy(source)[0], xy(source)[0]], [[]], [[[0, 0]]],
                      [[[0, 0], [math.nan, 1]]], [[[0, 0], [181, 1]]],
                      [[[0, 0], [0, 91]]], [[[0, 0], [True, 1]]],
                      [[[0, 0, 0], [0, 0, math.inf]]], [[[0, 0], [0, 0, False]]],
                      [[[0, 0], [0, 0, "1"]]], [[[0, 0], [0, 0, 0, 0]]]):
            with self.subTest(parts=parts):
                with self.assertRaises((TypeError, ValueError)):
                    build_record(source, parts, "rebuilt")
        with self.assertRaisesRegex(ValueError, "exact order"):
            build_record(source, [list(reversed(xy(source)[0]))[:-1]], "original")
        for invalid in (None, {}, {"segments": {}}, {"segments": [None]},
                        {"segments": [{"routePoints": None}]},
                        {"segments": [{"routePoints": [1, 2]}]}, {"segments": []}):
            with self.subTest(source=invalid):
                with self.assertRaises((TypeError, ValueError)):
                    build_record(invalid, [], "original")
        with self.assertRaises(ValueError):
            build_record(source, xy(source), "other")

    def test_nonfinite_arithmetic_never_leaks_into_metrics(self):
        source = fixture()
        # Unlike +/-1e308 in three points, these finite heights overflow the
        # *filtered cumulative* ascent (1.074 + .7518)e308 > float maximum.
        parts = [[[104, 30, -1.79e308], [104.001, 30, 1.79e308], [104, 30, 1.79e308]]]
        metrics = build_record(source, parts, "original")["route_metrics"]
        self.assertIsNone(metrics["elevation_gain_m"])
        self.assertIsNone(metrics["elevation_loss_m"])
        json.dumps(metrics, allow_nan=False)
        source["elapsed"] = 1e308
        metrics = build_record(source, xy(source), "original", {
            "total_duration_s": {"path": "elapsed", "unit": "h"}})["route_metrics"]
        self.assertIsNone(metrics["total_duration_s"])
        source["elapsed"] = 5e-324
        metrics = build_record(source, xy(source), "original", {
            "total_duration_s": {"path": "elapsed", "unit": "s"}})["route_metrics"]
        self.assertIsNone(metrics["average_speed_mps"])
        json.dumps(metrics, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
