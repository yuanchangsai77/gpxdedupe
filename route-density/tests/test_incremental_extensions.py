import gzip
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from route_semantics.city_pipeline import ingest
from route_semantics.city_finalize import finalize
from route_semantics.city_store import pack
from route_semantics.delivery import export_geometries
from route_semantics.elevation_cache import ElevationCache, ObservedElevation, interpolate_short_gaps
from route_semantics.geojson_stream import features
from route_semantics.incremental_export import upgrade
from route_semantics.incremental_store import prepare
from route_semantics import region_batch
import test_incremental as fixtures


class ExtensionTests(unittest.TestCase):
    setUp = fixtures.IncrementalTests.setUp
    tearDown = fixtures.IncrementalTests.tearDown

    def test_expanded_range_recovers_height_without_moving_geometry(self):
        geometry = [[[104, 30.0005], [104.002, 30.0005]]]
        with sqlite3.connect(self.database) as db:
            db.execute("UPDATE routes SET rebuilt=? WHERE id=1", (pack(geometry),))
        export_geometries(self.database, [{"id": 1, "keep": True, "kind": "rebuilt", "reason": "test"}], self.existing / "routes.geojson")
        (self.existing / "report.json").write_text('{"total":2,"exported_routes":1}')
        (self.existing / "decisions.csv").write_text('route_id,selected,geometry_kind\n1,1,rebuilt\n2,0,none\n')
        (self.existing / "selected_routes.ndjson").write_text('{"route_id":1}\n')
        prepare(self.database, self.cache)
        strict = upgrade(self.database, self.cache, self.existing, self.root / "strict", expanded_distance=20, maximum_gap=0, smooth_estimates=False)
        broad = upgrade(self.database, self.cache, self.existing, self.root / "broad")
        self.assertEqual(strict["xy_routes"], 1)
        self.assertEqual(broad["xyz_routes"], 1)
        self.assertEqual(broad["original_ordered_points"], 2)
        points = next(features(self.root / "broad/routes.geojson"))["geometry"]["coordinates"]
        self.assertEqual([[p[:2] for p in part] for part in points], geometry)

    def test_smooth_estimates_are_default_marked_and_reusable(self):
        geometry = [[[104, 30.002], [104.001, 30.002], [104.002, 30.002]]]
        with sqlite3.connect(self.database) as db:
            db.execute("UPDATE routes SET rebuilt=? WHERE id=1", (pack(geometry),))
        export_geometries(self.database, [{"id": 1, "keep": True, "kind": "rebuilt", "reason": "test"}], self.existing / "routes.geojson")
        (self.existing / "report.json").write_text('{"total":2,"exported_routes":1}')
        (self.existing / "decisions.csv").write_text('route_id,selected,geometry_kind\n1,1,rebuilt\n2,0,none\n')
        (self.existing / "selected_routes.ndjson").write_text('{"route_id":1}\n')
        prepare(self.database, self.cache)
        strict = upgrade(self.database, self.cache, self.existing, self.root / "strict", smooth_estimates=False)
        self.assertEqual(strict["xy_routes"], 1)
        estimated = upgrade(self.database, self.cache, self.existing, self.root / "smooth")
        self.assertEqual(estimated["xyz_routes"], 1)
        self.assertEqual(estimated["smooth_estimated_routes"], 1)
        self.assertEqual(estimated["smooth_estimated_points"], 3)
        result = next(features(self.root / "smooth/routes.geojson"))
        self.assertEqual([[p[:2] for p in part] for part in result["geometry"]["coordinates"]], geometry)
        detail = result["properties"]["elevation_estimates"][0]
        self.assertEqual(detail["match_radius_m"], 300)
        self.assertEqual(detail["part_index"], 0)
        again = upgrade(self.database, self.cache, self.root / "smooth", self.root / "again")
        repeated = next(features(self.root / "again/routes.geojson"))
        self.assertEqual(result, repeated)
        self.assertEqual(again["smooth_estimated_points"], 0)
        self.assertEqual(again["smooth_estimated_routes"], 1)

    def test_cli_defaults_to_smoothing_and_supports_explicit_disable(self):
        from route_semantics.incremental import main
        base = ["incremental", "upgrade", "--database", "db", "--cache", "cache",
                "--existing-output", "old", "--output-dir", "new"]
        for flags, expected in (([], True), (["--no-smooth-estimates"], False),
                                (["--smooth-estimates"], True)):
            with patch("sys.argv", base + flags), patch(
                "route_semantics.incremental_export.upgrade", return_value={}
            ) as command:
                main()
                self.assertIs(command.call_args.args[-1], expected)

    def test_region_defaults_to_smoothing_and_supports_explicit_disable(self):
        manifest = self.manifest()
        region = region_batch.load_regions(manifest)[0]
        with patch("route_semantics.incremental_export.upgrade", return_value={}) as command:
            region_batch.execute(region)
            self.assertIs(command.call_args.kwargs["smooth_estimates"], True)
            region_batch.execute({**region, "smooth_estimates": False})
            self.assertIs(command.call_args.kwargs["smooth_estimates"], False)

    def test_region_smooth_estimate_setting_is_boolean(self):
        manifest = self.manifest()
        config = json.loads(manifest.read_text())
        config["defaults"]["smooth_estimates"] = "true"
        manifest.write_text(json.dumps(config))
        with self.assertRaisesRegex(ValueError, "smooth_estimates must be boolean"):
            region_batch.load_regions(manifest)
        config["defaults"]["smooth_estimates"] = True
        manifest.write_text(json.dumps(config))
        self.assertTrue(all(r["smooth_estimates"] for r in region_batch.load_regions(manifest)))

    def test_conflicting_heights_are_not_forced_by_widening_or_interpolation(self):
        prepare(self.database, self.cache)
        observations = {"samples": [[104,30,100], [104.001,30,110], [104.001,30,210], [104.002,30,120]], "segments": []}
        with sqlite3.connect(self.cache) as db:
            db.execute("UPDATE prepared SET elevations=? WHERE route_id=1", (pack(observations),))
        report = upgrade(self.database, self.cache, self.existing, self.root / "new", maximum_gap=300)
        self.assertEqual(report["xy_routes"], 1)
        self.assertEqual(report["height_conflict_points"], 1)
        self.assertEqual(report["interpolated_points"], 0)

    def test_plain_database_can_read_original_gzip_without_reingestion(self):
        raw = self.source.read_bytes()
        compressed = self.source.with_name(self.source.name+".gz")
        compressed.write_bytes(gzip.compress(raw))
        self.source.unlink()
        report = prepare(self.database, self.cache, source_root=self.root)
        self.assertEqual(report["prepared"], 2)
        with sqlite3.connect(self.cache) as db:
            self.assertEqual(json.loads(db.execute("SELECT business_id FROM prepared WHERE route_id=1").fetchone()[0]), "business-0")
        with sqlite3.connect(self.database) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM routes").fetchone()[0], 2)
        integrity = finalize(self.database)["source_integrity"][0]
        self.assertTrue(integrity["record_hashes_match_ingestion"])
        self.assertEqual(integrity["compression"], "gzip")

    def test_all_compressed_export_inputs_are_supported(self):
        prepare(self.database, self.cache)
        for path in list(self.existing.iterdir()):
            path.with_name(path.name+".gz").write_bytes(gzip.compress(path.read_bytes()))
            path.unlink()
        report = upgrade(self.database, self.cache, self.existing, self.root / "new")
        self.assertEqual(report["routes"], 2)
        self.assertEqual(len(list(features(self.root / "new/routes.geojson"))), 2)

    def manifest(self, first_database=None):
        path = self.root / "regions.json"
        path.write_text(json.dumps({"version": 1, "defaults": {"source_root": "."}, "regions": [
            {"name": "first", "database": str(first_database or self.database), "cache": "first-cache.db", "existing_output": str(self.existing), "output_dir": "first-output"},
            {"name": "second", "database": str(self.database), "cache": "second-cache.db", "existing_output": str(self.existing), "output_dir": "second-output"},
        ]}))
        return path

    def test_region_queue_is_ordered_resumable_and_settings_invalidate_skip(self):
        self.source.with_name(self.source.name+".gz").write_bytes(gzip.compress(self.source.read_bytes()))
        self.source.unlink()
        manifest = self.manifest()
        with patch.object(region_batch, "execute", wraps=region_batch.execute) as execute:
            report = region_batch.run_regions(manifest)
            self.assertEqual(report["processed"], 2)
            self.assertEqual([call.args[0]["name"] for call in execute.call_args_list], ["first", "second"])
            again = region_batch.run_regions(manifest)
            self.assertEqual(again["reused"], 2)
            self.assertEqual(execute.call_count, 2)
            config = json.loads(manifest.read_text())
            config["defaults"]["expanded_match_m"] = 60
            manifest.write_text(json.dumps(config))
            changed = region_batch.run_regions(manifest)
            self.assertEqual(changed["processed"], 2)
            self.assertEqual(execute.call_count, 4)

    def test_replay_region_uses_configured_parallelism_and_limit_is_not_complete(self):
        manifest = self.root / "replay-list.json"
        manifest.write_text(json.dumps({"regions": [{
            "name": "replay", "mode": "replay", "database": str(self.database),
            "cache": "replay-cache.db", "graph_version": "g2", "workers": 32,
            "max_inflight": 8, "limit": 100,
        }]}))
        with patch("route_semantics.control_replay.run", return_value={"state":"batch_finished","requests":1}) as run:
            report = region_batch.run_regions(manifest)
            self.assertEqual(report["state"], "incomplete")
            self.assertEqual(run.call_args.args[4:7], (32,8,100))

    def test_region_failure_continues_and_later_resume_only_processes_failed_region(self):
        manifest = self.manifest(self.root / "absent.sqlite3")
        report = region_batch.run_regions(manifest)
        self.assertEqual(report["state"], "failed")
        self.assertEqual(report["failed"], 1)
        self.assertTrue((self.root / "second-output/routes.geojson").is_file())
        config = json.loads(manifest.read_text())
        config["regions"][0]["database"] = str(self.database)
        manifest.write_text(json.dumps(config))
        report = region_batch.run_regions(manifest)
        self.assertEqual(report["processed"], 1)
        self.assertEqual(report["reused"], 1)

    def test_region_stop_on_error_and_shared_output_rejection(self):
        manifest = self.manifest(self.root / "absent.sqlite3")
        report = region_batch.run_regions(manifest, stop_on_error=True)
        self.assertEqual(report["processed"], 0)
        self.assertFalse((self.root / "second-output").exists())
        config = json.loads(manifest.read_text())
        config["regions"][1]["output_dir"] = config["regions"][0]["output_dir"]
        manifest.write_text(json.dumps(config))
        with self.assertRaisesRegex(ValueError, "separate new output"):
            region_batch.run_regions(manifest)


class GzipAndGapTests(unittest.TestCase):
    def test_optional_osm_xml_gzip_is_streamed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            osm = root / "map.osm.gz"
            osm.write_bytes(gzip.compress(b'<osm><node id="1" lon="104" lat="30"><tag k="ele" v="321"/></node></osm>'))
            cache = ElevationCache(root / "cache.db")
            cache.import_osm(osm)
            self.assertEqual(cache.sample([104,30]), (321,"osm"))
            cache.close()

    def test_gzip_ingest_offsets_and_finalization_use_uncompressed_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            records = [{"topRouteId": str(i), "segments": [{"routePoints": [{"longitude":104,"latitude":30}, {"longitude":104.001,"latitude":30}]}]} for i in range(2)]
            lines = [(json.dumps(r)+"\n").encode() for r in records]
            raw = b"".join(lines)
            path = root / "routes.ndjson.gz"
            path.write_bytes(gzip.compress(raw))
            database = root / "routes.db"
            ingest(path, database)
            with sqlite3.connect(database) as db:
                rows = db.execute("SELECT source_offset,content_sha256 FROM routes ORDER BY id").fetchall()
                self.assertEqual(rows, [(0,hashlib.sha256(lines[0]).hexdigest()), (len(lines[0]),hashlib.sha256(lines[1]).hexdigest())])
                self.assertEqual(db.execute("SELECT offset FROM sources").fetchone()[0], len(raw))
                db.execute("UPDATE routes SET state='failed'")
            report = finalize(database)
            integrity = report["source_integrity"][0]
            self.assertTrue(integrity["record_hashes_match_ingestion"])
            self.assertEqual(integrity["uncompressed_sha256"], hashlib.sha256(raw).hexdigest())
            self.assertEqual(integrity["file_sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertEqual(ingest(path, database)["total"], 2)

    def test_truncated_gzip_does_not_mark_ingestion_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "broken.gz"
            path.write_bytes(gzip.compress(b'{"segments":[]}\n')[:-4])
            database = root / "source.db"
            with self.assertRaises((EOFError, gzip.BadGzipFile)):
                ingest(path, database)
            with sqlite3.connect(database, timeout=0) as db:
                self.assertEqual(db.execute("SELECT complete FROM sources").fetchone()[0], 0)

    def test_short_gap_interpolation_has_distance_slope_and_conflict_limits(self):
        points = [[104+i*.0001,30] for i in range(4)]
        heights = [100,None,None,103]
        self.assertEqual(interpolate_short_gaps(points, heights, [False]*4), [1,2])
        self.assertAlmostEqual(heights[1], 101)
        for values, protected, maximum in [([100,None,None,103],[False,True,False,False],100), ([100,None,None,200],[False]*4,100), ([100,None,None,103],[False]*4,10), ([None,100,101,None],[False]*4,100)]:
            before = list(values)
            self.assertEqual(interpolate_short_gaps(points,values,protected,maximum), [])
            self.assertEqual(values,before)

    def test_expansion_never_overrides_ambiguous_crossing_height(self):
        observed = ObservedElevation({"samples": [], "segments": [[[104,30,100],[104.001,30,110]], [[104,30,200],[104.001,30,210]]]}, maximum_distance=80)
        self.assertEqual(observed.lookup([104.0005,30.0005],80), (None,"conflict"))
