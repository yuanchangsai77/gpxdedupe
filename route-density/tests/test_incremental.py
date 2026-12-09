import csv
import hashlib
import json
from pathlib import Path
import sqlite3
import struct
import tempfile
import threading
import unittest
from unittest.mock import patch

from route_semantics import city_pipeline
from route_semantics.city_store import CityStore, pack, unpack
from route_semantics.control_replay import run, apply
from route_semantics.delivery import export_geometries
from route_semantics.elevation_cache import ElevationCache, ObservedElevation
from route_semantics.geojson_stream import features
from route_semantics.incremental_export import upgrade
from route_semantics.incremental_store import prepare, controls_from_definition


class Engine:
    calls = 0
    lock = threading.Lock()

    def __init__(self, url, graph):
        self.graph_version = graph
        self.route_request_count = 0

    def wait_ready(self):
        pass

    def route(self, controls, mode):
        with self.lock:
            Engine.calls += 1
        self.route_request_count += 1
        return {"geometry": {"coordinates": controls}, "directed_edges": [1], "osm_way_ids": [1]}


class IncrementalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.database = self.root / "routes.sqlite3"
        self.cache = self.root / "compact.sqlite3"
        self.source = self.root / "原始.ndjson"
        records = []
        for i in range(2):
            records.append({"topRouteId": "business-0" if i == 0 else 1234, "segments": [{"routePoints": [
                {"longitude": 104+j*.001, "latitude": 30+i*.01, "altitude": 100+j*10}
                for j in range(3)
            ]}]})
        self.source.write_text("".join(json.dumps(r)+"\n" for r in records))
        city_pipeline.ingest(self.source, self.database)
        with patch.object(city_pipeline, "GraphHopperAdapter", Engine):
            city_pipeline.reconstruct(self.database, "http://localhost", "g1", workers=2)
        self.existing = self.root / "old-result"
        self.existing.mkdir()
        export_geometries(self.database, [
            {"id": i, "keep": True, "kind": "original", "reason": "synthetic"} for i in (1, 2)
        ], self.existing / "routes.geojson")
        (self.existing / "report.json").write_text(json.dumps({"total": 2, "exported_routes": 2}))
        (self.existing / "run-state.json").write_text('{"state":"succeeded"}')
        (self.existing / "decisions.csv").write_text('route_id,selected,geometry_kind\n1,1,original\n2,1,original\n')
        (self.existing / "selected_routes.ndjson").write_text('{"route_id":1}\n{"route_id":2}\n')

    def tearDown(self):
        self.temp.cleanup()

    def snapshot(self):
        with sqlite3.connect(self.database) as db:
            return db.execute("SELECT * FROM routes ORDER BY id").fetchall()

    def test_upgrade_reuses_all_geometry_and_selection_without_routing(self):
        old = self.snapshot()
        self.assertEqual(prepare(self.database, self.cache)["prepared"], 2)
        self.assertEqual(prepare(self.database, self.cache)["reused"], 2)
        before = hashlib.sha256((self.existing / "routes.geojson").read_bytes()).hexdigest()
        with patch.object(Engine, "route", side_effect=AssertionError("must not route")):
            report = upgrade(self.database, self.cache, self.existing, self.root / "new-result")
        self.assertEqual(report["routing_requests"], 0)
        self.assertEqual(report["xyz_routes"], 2)
        exported = list(features(self.root / "new-result/routes.geojson"))
        self.assertEqual([f["properties"]["routeid"] for f in exported], ["business-0", 1234])
        self.assertEqual(exported[0]["geometry"]["coordinates"][0][1], [104.001, 30, 110])
        self.assertEqual(self.snapshot(), old)
        self.assertEqual(hashlib.sha256((self.existing / "routes.geojson").read_bytes()).hexdigest(), before)
        with (self.root / "new-result/decisions.csv").open(encoding="utf-8-sig") as f:
            self.assertEqual(next(csv.DictReader(f))["routeid"], "business-0")

    def test_source_relocation_and_hash_mismatch(self):
        moved = self.root / "moved.ndjson"
        self.source.rename(moved)
        prepare(self.database, self.cache, {str(self.source.resolve()): str(moved)})
        bad = self.root / "bad-cache.sqlite3"
        moved.write_text(moved.read_text().replace('business-0', 'business-X'))
        with self.assertRaisesRegex(ValueError, "source record mismatch"):
            prepare(self.database, bad, {str(self.source.resolve()): str(moved)})

    def test_missing_heights_keep_consistent_xy_instead_of_zero(self):
        prepare(self.database, self.cache)
        with sqlite3.connect(self.cache) as db:
            db.execute("UPDATE prepared SET elevations=? WHERE route_id=1", (pack({"samples": [], "segments": []}),))
        report = upgrade(self.database, self.cache, self.existing, self.root / "new-result")
        self.assertEqual(report["xy_routes"], 1)
        points = next(features(self.root / "new-result/routes.geojson"))["geometry"]["coordinates"][0]
        self.assertTrue(all(len(p) == 2 for p in points))

    def test_wrong_database_geometry_or_stale_export_is_rejected(self):
        prepare(self.database, self.cache)
        with sqlite3.connect(self.database) as db:
            db.execute("UPDATE routes SET parts=? WHERE id=1", (pack([[[104, 30], [104.5, 30]]]),))
        with self.assertRaisesRegex(ValueError, "selected geometry changed"):
            upgrade(self.database, self.cache, self.existing, self.root / "bad-result")
        self.assertFalse((self.root / "bad-result/routes.geojson").exists())
        self.assertEqual(json.loads((self.root / "bad-result/run-state.json").read_text())["state"], "failed")

    def test_same_graph_reuses_stage2_and_new_graph_plans_once_and_resumes(self):
        prepare(self.database, self.cache)
        Engine.calls = 0
        reused = run(self.database, self.cache, "g1", workers=64, max_inflight=2, adapter_factory=Engine)
        self.assertEqual(reused["source_reused"], 2)
        self.assertEqual(Engine.calls, 0)
        report = run(self.database, self.cache, "g2", workers=64, max_inflight=2, adapter_factory=Engine)
        self.assertEqual(report["planned"], 2)
        self.assertEqual(report["requests"], 2)
        self.assertLessEqual(report["max_inflight"], 2)
        self.assertEqual(Engine.calls, 2)
        again = run(self.database, self.cache, "g2", workers=64, adapter_factory=Engine)
        self.assertEqual(again["resume_reused"], 2)
        self.assertEqual(Engine.calls, 2)
        self.assertEqual(apply(self.database, self.cache)["applied"], 2)
        self.assertEqual(apply(self.database, self.cache)["applied"], 0)
        with sqlite3.connect(self.database) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM routes WHERE graph_version='g2' AND state='candidate'").fetchone()[0], 2)

    def test_rejected_plans_are_not_retried_or_applied(self):
        prepare(self.database, self.cache)
        class WrongEngine(Engine):
            def route(self, controls, mode):
                result = super().route(controls, mode)
                result["geometry"]["coordinates"] = [[104, 31], [104.002, 31]]
                return result
        old = self.snapshot()
        report = run(self.database, self.cache, "g2", adapter_factory=WrongEngine)
        self.assertEqual(report["requests"], 2)
        self.assertEqual(apply(self.database, self.cache)["applied"], 0)
        self.assertEqual(self.snapshot(), old)

    def test_transient_engine_failure_saves_progress_and_can_resume(self):
        from urllib.error import URLError
        prepare(self.database, self.cache)
        class Offline(Engine):
            def route(self, controls, mode):
                raise URLError("service unavailable")
        with self.assertRaisesRegex(RuntimeError, "progress saved"):
            run(self.database, self.cache, "g2", adapter_factory=Offline)
        report = run(self.database, self.cache, "g2", adapter_factory=Engine)
        self.assertEqual(report["planned"], 2)

    def test_constraints_and_missing_control_evidence_are_not_silently_replaced(self):
        self.assertEqual(controls_from_definition({"mandatory_edges": [1]}), [])
        self.assertEqual(controls_from_definition({"definitions": []}), [])

    def test_rebuilt_geometry_is_enriched_without_replanning(self):
        export_geometries(self.database, [
            {"id": i, "keep": True, "kind": "rebuilt", "reason": "synthetic"} for i in (1, 2)
        ], self.existing / "routes.geojson")
        (self.existing / "decisions.csv").write_text('route_id,selected,geometry_kind\n1,1,rebuilt\n2,1,rebuilt\n')
        prepare(self.database, self.cache)
        Engine.calls = 0
        report = upgrade(self.database, self.cache, self.existing, self.root / "new-result")
        self.assertEqual(report["xyz_routes"], 2)
        self.assertEqual(Engine.calls, 0)

    def test_changed_controls_invalidate_replay_resume(self):
        prepare(self.database, self.cache)
        run(self.database, self.cache, "g2", adapter_factory=Engine)
        with sqlite3.connect(self.database) as db:
            db.execute("UPDATE routes SET definition=? WHERE id=1", (pack({"changed": True}),))
        with self.assertRaisesRegex(ValueError, "stored controls stale"):
            run(self.database, self.cache, "g2", adapter_factory=Engine)

    def test_invalid_original_records_do_not_block_valid_business_mapping(self):
        source = self.root / "invalid.ndjson"
        source.write_text('not JSON\n')
        city_pipeline.ingest(source, self.database)
        report = prepare(self.database, self.cache)
        self.assertEqual(report["invalid_records_without_id"], 1)
        with sqlite3.connect(self.cache) as db:
            self.assertEqual(json.loads(db.execute("SELECT business_id FROM prepared WHERE route_id=3").fetchone()[0]), None)

    def test_local_dem_fills_only_unresolved_original_heights(self):
        prepare(self.database, self.cache)
        with sqlite3.connect(self.cache) as db:
            db.execute("UPDATE prepared SET elevations=? WHERE route_id=1", (pack({"samples": [], "segments": []}),))
        dem = self.root / "dem"
        dem.mkdir()
        (dem / "N30E104.hgt").write_bytes(struct.pack(">4h", 200, 200, 200, 200))
        report = upgrade(self.database, self.cache, self.existing, self.root / "new-result", dem_dir=dem)
        self.assertEqual(report["xyz_routes"], 2)
        self.assertEqual(report["dem_points"], 3)
        self.assertEqual(report["original_direct_points"], 3)

    def test_normal_delivery_can_output_business_id_without_manual_sql(self):
        from route_semantics.delivery import select
        prepare(self.database, self.cache)
        output = self.root / "normal-delivery"
        report = select(self.database, output, metadata_cache=self.cache)
        self.assertEqual(report["exported_routes"], 2)
        self.assertEqual([f["properties"]["routeid"] for f in features(output / "routes.geojson")], ["business-0", 1234])
        with (output / "decisions.csv").open(encoding="utf-8-sig") as stream:
            self.assertEqual([r["routeid"] for r in csv.DictReader(stream)], ["business-0", "1234"])


class ElevationAndStreamingTests(unittest.TestCase):
    def test_geotiff_sampling_and_nodata(self):
        try:
            import rasterio
        except ImportError:
            self.skipTest("optional rasterio is not installed")
        import numpy as np
        from rasterio.transform import from_origin
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dem = root / "dem"
            dem.mkdir()
            with rasterio.open(dem / "copernicus-test.tif", "w", driver="GTiff", height=2, width=2, count=1, dtype="float32", crs="EPSG:4326", transform=from_origin(104, 31, .5, .5), nodata=-9999) as dataset:
                dataset.write(np.array([[100, 200], [300, -9999]], dtype="float32"), 1)
            cache = ElevationCache(root / "cache.db", dem)
            self.assertEqual(cache.sample([104.25, 30.75]), (100, "dem"))
            self.assertEqual(cache.sample([104.75, 30.25]), (None, "missing"))
            cache.close()

    def test_original_height_matching_respects_gaps_and_conflicts(self):
        a, b = [104, 30, 100], [104.001, 30, 110]
        observed = ObservedElevation({"samples": [a, b], "segments": [[a, b]]})
        self.assertAlmostEqual(observed.sample([104.0005, 30]), 105)
        self.assertIsNone(observed.sample([104.0005, 30.01]))
        no_bridge = ObservedElevation({"samples": [a, b], "segments": []})
        self.assertIsNone(no_bridge.sample([104.0005, 30]))
        conflict = ObservedElevation({"samples": [a, [104, 30, 200]], "segments": []})
        self.assertIsNone(conflict.sample(a))

    def test_hgt_bilinear_cache_nodata_and_invalidation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dem = root / "dem"
            dem.mkdir()
            tile = dem / "N30E104.hgt"
            tile.write_bytes(struct.pack(">4h", 100, 200, 300, 400))
            cache = ElevationCache(root / "cache.db", dem)
            self.assertEqual(cache.sample([104.5, 30.5]), (250, "dem"))
            self.assertEqual(cache.sample([105.5, 30.5]), (None, "missing"))
            cache.close()
            tile.write_bytes(struct.pack(">4h", -32768, 200, 300, 400))
            cache = ElevationCache(root / "cache.db", dem)
            self.assertEqual(cache.sample([104.5, 30.5]), (None, "missing"))
            cache.close()

    def test_osm_only_uses_explicit_node_heights_and_resumes_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            osm = root / "data.osm"
            osm.write_text('<osm><node id="1" lon="104" lat="30"><tag k="ele" v="123"/></node><node id="2" lon="104.1" lat="30"/></osm>')
            cache = ElevationCache(root / "cache.db")
            cache.import_osm(osm)
            cache.import_osm(osm)
            self.assertEqual(cache.sample([104, 30]), (123, "osm"))
            self.assertEqual(cache.sample([104.1, 30]), (None, "missing"))
            cache.close()

    def test_geojson_stream_crosses_chunks_and_rejects_truncation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            original = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"text": "中"*70000}, "geometry": None}]}
            path.write_text(json.dumps(original, ensure_ascii=False))
            self.assertEqual(list(features(path)), original["features"])
            path.write_text(path.read_text()[:-5])
            with self.assertRaises(ValueError):
                list(features(path))

    def test_streaming_memory_does_not_scale_with_collection_size(self):
        import tracemalloc
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "large.json"
            item = json.dumps({"type": "Feature", "properties": {"note": "x" * 1000}, "geometry": None})
            with path.open("w") as stream:
                stream.write('{"type":"FeatureCollection","features":[')
                for i in range(6000):
                    stream.write(("," if i else "") + item)
                stream.write("]}")
            tracemalloc.start()
            try:
                count = sum(1 for _ in features(path))
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
            self.assertEqual(count, 6000)
            self.assertLess(peak, 2 * 1024 * 1024)
