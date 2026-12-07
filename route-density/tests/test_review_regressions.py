import fcntl
import sqlite3
import unittest

import test_incremental as fixtures
from route_semantics.city_pipeline import ingest
from route_semantics.city_store import pack, unpack
from route_semantics.control_replay import run, apply
from route_semantics.incremental_export import upgrade
from route_semantics.incremental_store import prepare


class ReviewRegressions(unittest.TestCase):
    setUp = fixtures.IncrementalTests.setUp
    tearDown = fixtures.IncrementalTests.tearDown
    snapshot = fixtures.IncrementalTests.snapshot

    def test_apply_refuses_replay_from_before_prepared_controls_changed(self):
        prepare(self.database, self.cache)
        run(self.database, self.cache, "g2", adapter_factory=fixtures.Engine)
        with sqlite3.connect(self.database) as db:
            payload = unpack(db.execute("SELECT definition FROM routes WHERE id=1").fetchone()[0])
            payload["products"][0]["controls"][0]["coordinate"][0] += .00005
            db.execute("UPDATE routes SET definition=? WHERE id=1", (pack(payload),))
        prepare(self.database, self.cache)
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "stale"):
            apply(self.database, self.cache)
        self.assertEqual(self.snapshot(), before)

    def test_upgrade_rejects_cache_at_export_path_before_any_overwrite(self):
        output = self.root / "new"
        cache = output / "routes.geojson"
        prepare(self.database, cache)
        before = cache.read_bytes()
        with self.assertRaisesRegex(ValueError, "overlap|collid"):
            upgrade(self.database, cache, self.existing, output)
        self.assertEqual(cache.read_bytes(), before)

    def test_ingest_cannot_write_while_incremental_reader_holds_shared_lock(self):
        other = self.root / "additional.ndjson"
        other.write_bytes(self.source.read_bytes())
        before = self.snapshot()
        with open(str(self.database)+".runner.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                ingest(other, self.database)
        self.assertEqual(self.snapshot(), before)

    def test_duplicate_decisions_do_not_pass_count_only_validation(self):
        prepare(self.database, self.cache)
        (self.existing / "decisions.csv").write_text('route_id,selected,geometry_kind\n1,1,original\n1,1,original\n')
        with self.assertRaises((ValueError, sqlite3.IntegrityError)):
            upgrade(self.database, self.cache, self.existing, self.root / "new")

    def test_selected_route_never_silently_exports_null_business_id(self):
        from route_semantics.delivery import export_geometries
        prepare(self.database, self.cache)
        with sqlite3.connect(self.cache) as db:
            db.execute("UPDATE prepared SET business_id='null' WHERE route_id=1")
        with self.assertRaisesRegex(ValueError, "business ID"):
            export_geometries(self.database, [{"id":1,"keep":True,"kind":"original","reason":"test"}], self.root / "out.geojson", self.cache)
