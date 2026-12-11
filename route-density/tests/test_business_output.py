"""End-to-end full business record output, including legacy evidence recovery."""
import copy
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from route_semantics.city_pipeline import ingest
from route_semantics.city_store import pack
from route_semantics.delivery import export_geometries, select
from route_semantics.geojson_stream import features
from route_semantics.incremental_export import upgrade
from route_semantics.incremental_store import prepare


FIELD_MAP = {
    "total_distance_m": {"path": "summary.distance", "unit": "km"},
    "elevation_gain_m": {"path": "summary.ascent", "unit": "m"},
    "elevation_loss_m": {"path": "summary.descent", "unit": "m"},
    "total_duration_s": {"path": "summary.duration", "unit": "ms"},
    "average_speed_mps": {"path": "summary.speed", "unit": "km/h"},
}


def fixture():
    return {
        "synthetic": True, "topRouteId": "business-001", "activities": [96],
        "title": "完整字段合成样例", "custom": {"nested": [1, None, "保留"]},
        "summary": {"distance": 999, "ascent": 999, "descent": 999,
                    "duration": 120000, "speed": 999, "opaque": "unchanged"},
        "segments": [{"name": "part-one", "custom_segment": {"key": True},
                      "routePoints": [
                          {"longitude": 104, "latitude": 30, "altitude": 100,
                           "heartRate": 90, "timestamp": "2026-12-01T00:00:00Z"},
                          {"longitude": 104.001, "latitude": 30, "altitude": 120,
                           "heartRate": 100, "timestamp": "2026-12-01T00:02:00Z"},
                      ]}],
    }


class BusinessOutputTests(unittest.TestCase):
    def setup_input(self, root):
        raw = root / "input.ndjson"
        source = fixture()
        raw.write_text(json.dumps(source, ensure_ascii=False) + "\n", encoding="utf-8")
        database = root / "routes.sqlite3"
        ingest(raw, database)
        return source, raw, database

    def read_record(self, root):
        records = [json.loads(line) for line in (root / "routes.ndjson").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(records), 1)
        return records[0]

    def assert_complete(self, actual, original):
        self.assertEqual(actual["custom"], original["custom"])
        self.assertEqual(actual["topRouteId"], original["topRouteId"])
        self.assertEqual(actual["segments"][0]["custom_segment"], original["segments"][0]["custom_segment"])
        metrics = actual["route_metrics"]
        # DistanceCalc spherical distance, R=6371009, not the routing kernel.
        self.assertAlmostEqual(metrics["total_distance_m"], 96.2977672807818, places=6)
        self.assertEqual(metrics["total_duration_s"], 120)
        # AscentCalc: 100 * .7 + 120 * .3 = 106, accepted gain 6 m.
        self.assertEqual(metrics["elevation_gain_m"], 6)
        self.assertEqual(metrics["elevation_loss_m"], 0)
        self.assertAlmostEqual(actual["summary"]["distance"] * 1000, metrics["total_distance_m"])
        self.assertAlmostEqual(actual["summary"]["speed"] / 3.6, metrics["average_speed_mps"])
        self.assertEqual(actual["summary"]["opaque"], "unchanged")
        self.assertEqual(actual["_route_density"]["geometry_kind"], "original")

    def test_normal_delivery_reads_persisted_record_after_source_removed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, raw, database = self.setup_input(root)
            raw.unlink()
            output = root / "result"
            report = select(database, output, business_fields=FIELD_MAP)
            actual = self.read_record(output)
            self.assert_complete(actual, source)
            self.assertEqual(actual["segments"][0]["routePoints"], source["segments"][0]["routePoints"])
            self.assertIn("routes.ndjson", report["artifacts"])
            feature = next(features(output / "routes.geojson"))
            self.assertEqual(feature["properties"]["route_metrics"], actual["route_metrics"])
            self.assertEqual(json.loads((output / "run-state.json").read_text())["state"], "succeeded")

    def test_prepare_backfills_old_cache_and_upgrade_outputs_full_record(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, raw, database = self.setup_input(root)
            cache = root / "cache.sqlite3"
            prepare(database, cache)
            with sqlite3.connect(cache) as db:
                db.execute("DROP TABLE source_records")
            prepare(database, cache)
            old = root / "old"
            old.mkdir()
            export_geometries(database, [{"id": 1, "keep": True, "kind": "original", "reason": "test"}], old / "routes.geojson")
            (old / "report.json").write_text('{"total":1,"exported_routes":1}')
            (old / "run-state.json").write_text('{"state":"succeeded"}')
            raw.unlink()
            output = root / "new"
            upgrade(database, cache, old, output, business_fields=FIELD_MAP)
            actual = self.read_record(output)
            self.assert_complete(actual, source)
            feature = next(features(output / "routes.geojson"))
            self.assertEqual(feature["properties"]["route_metrics"], actual["route_metrics"])
            self.assertEqual(feature["properties"]["routeid"], source["topRouteId"])

    def test_legacy_database_without_record_table_recovers_verified_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, raw, database = self.setup_input(root)
            with sqlite3.connect(database) as db:
                db.execute("DROP TABLE route_records")
            actual_output = root / "output"
            select(database, actual_output, business_fields=FIELD_MAP)
            self.assert_complete(self.read_record(actual_output), source)
            with sqlite3.connect(database) as db:
                self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='route_records'").fetchone())

    def test_legacy_missing_original_fails_instead_of_silent_partial_export(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _, raw, database = self.setup_input(root)
            with sqlite3.connect(database) as db:
                db.execute("DROP TABLE route_records")
            raw.unlink()
            output = root / "output"
            with self.assertRaises((ValueError, FileNotFoundError)):
                select(database, output)
            self.assertEqual(json.loads((output / "run-state.json").read_text())["state"], "failed")

    def test_batch_field_mapping_changes_invalidate_resume_and_missing_output(self):
        from route_semantics.region_batch import run_regions
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _, _, database = self.setup_input(root)
            old = root / "old"
            old.mkdir()
            export_geometries(database, [{"id": 1, "keep": True, "kind": "original", "reason": "test"}], old / "routes.geojson")
            (old / "report.json").write_text('{"total":1,"exported_routes":1}')
            (old / "run-state.json").write_text('{"state":"succeeded"}')
            mapping = root / "fields.json"
            mapping.write_text(json.dumps(FIELD_MAP), encoding="utf-8")
            manifest = root / "regions.json"
            manifest.write_text(json.dumps({"regions": [{
                "name": "business", "database": str(database), "cache": "cache.db",
                "existing_output": str(old), "output_dir": "result",
                "business_fields": "fields.json",
            }]}), encoding="utf-8")
            self.assertEqual(run_regions(manifest)["processed"], 1)
            self.assertEqual(run_regions(manifest)["reused"], 1)
            modified = copy.deepcopy(FIELD_MAP)
            modified["total_distance_m"]["unit"] = "m"
            mapping.write_text(json.dumps(modified), encoding="utf-8")
            self.assertEqual(run_regions(manifest)["processed"], 1)
            actual = self.read_record(root / "result")
            self.assertEqual(actual["summary"]["distance"], actual["route_metrics"]["total_distance_m"])
            (root / "result/routes.ndjson").unlink()
            self.assertEqual(run_regions(manifest)["processed"], 1)

    def test_failed_business_export_preserves_previous_successful_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _, _, database = self.setup_input(root)
            output = root / "result"
            select(database, output, business_fields=FIELD_MAP)
            before = {name: (output / name).read_bytes() for name in ("routes.geojson", "routes.ndjson")}
            with self.assertRaises(ValueError):
                select(database, output, business_fields={"total_distance_m": {"path": "summary.distance", "unit": "seconds"}})
            for name, contents in before.items():
                self.assertEqual((output / name).read_bytes(), contents)
            self.assertEqual(json.loads((output / "run-state.json").read_text())["state"], "failed")

    def test_upgrade_rebuilt_uses_final_geometry_not_stale_source_statistics(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, _, database = self.setup_input(root)
            rebuilt = [[[104, 30, 100], [104.001, 30.001, 130], [104.001, 30, 120]]]
            with sqlite3.connect(database) as db:
                db.execute("UPDATE routes SET state='candidate',rebuilt=?,graph_version='g1',algorithm_version='a1' WHERE id=1", (pack(rebuilt),))
            cache = root / "cache.sqlite3"
            prepare(database, cache)
            old = root / "old"
            old.mkdir()
            export_geometries(database, [{"id": 1, "keep": True, "kind": "rebuilt", "reason": "test"}], old / "routes.geojson")
            (old / "report.json").write_text('{"total":1,"exported_routes":1}')
            (old / "run-state.json").write_text('{"state":"succeeded"}')
            output = root / "new"
            upgrade(database, cache, old, output, business_fields=FIELD_MAP)
            actual = self.read_record(output)
            self.assertEqual(actual["custom"], source["custom"])
            self.assertEqual(actual["_route_density"]["geometry_kind"], "rebuilt")
            # EMA 100 -> 109 -> 112.3 keeps ascending despite raw 130 -> 120.
            self.assertAlmostEqual(actual["route_metrics"]["elevation_gain_m"], 12.3)
            self.assertEqual(actual["route_metrics"]["elevation_loss_m"], 0)
            self.assertAlmostEqual(actual["summary"]["ascent"], 12.3)
            self.assertEqual(actual["summary"]["descent"], 0)
            self.assertEqual(len(actual["segments"][0]["routePoints"]), 3)
            self.assertIsNone(actual["segments"][0]["routePoints"][1]["heartRate"])


if __name__ == "__main__":
    unittest.main()
