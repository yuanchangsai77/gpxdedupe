"""Resumable business IDs and compact ordered controls beside an existing DB."""
from functools import wraps
import fcntl
import hashlib
import json
import math
from pathlib import Path
import sqlite3

from .city_store import CityStore, pack, unpack

VERSION = "incremental-store-1"


def locked_cache(function):
    @wraps(function)
    def locked(database, cache, *args, **kwargs):
        if Path(database).resolve() == Path(cache).resolve():
            raise ValueError("cache must differ from input database")
        Path(cache).parent.mkdir(parents=True, exist_ok=True)
        with open(str(cache)+".lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if function.__name__ == "apply":
                return function(database, cache, *args, **kwargs)
            with open(str(database)+".runner.lock", "a") as source_lock:
                fcntl.flock(source_lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
                return function(database, cache, *args, **kwargs)
    return locked


def digest(value):
    return hashlib.sha256(value or b"").hexdigest()


def connect(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript("""
    PRAGMA journal_mode=WAL;
    PRAGMA synchronous=NORMAL;
    PRAGMA temp_store=FILE;
    CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
    CREATE TABLE IF NOT EXISTS prepared(
      route_id INTEGER PRIMARY KEY,source_sha TEXT NOT NULL,definition_sha TEXT NOT NULL,
      business_id TEXT NOT NULL,controls BLOB NOT NULL,elevations BLOB NOT NULL);
    CREATE TABLE IF NOT EXISTS source_records(
      route_id INTEGER PRIMARY KEY,source_sha TEXT NOT NULL,record BLOB NOT NULL);
    CREATE TABLE IF NOT EXISTS replay(
      route_id INTEGER PRIMARY KEY,cache_key TEXT NOT NULL,graph_version TEXT NOT NULL,
      state TEXT NOT NULL,geometry BLOB,payload BLOB,elapsed_s REAL,requests INTEGER);
    """)
    return db


def height(point):
    for key in ("altitude", "elevation", "ele"):
        value = point.get(key)
        if isinstance(value, bool) or value is None:
            continue
        try:
            value = float(value)
        except (ValueError, TypeError):
            continue
        if math.isfinite(value):
            return value
    return None


def observed_heights(record):
    # Keep actual adjacency: never interpolate across missing heights or parts.
    parts = []
    for part in record.get("segments", []):
        points = []
        for point in part.get("routePoints", []):
            value = height(point)
            coordinate = [point.get("longitude"), point.get("latitude"), value]
            if value is None or any(
                isinstance(v, bool) or not isinstance(v, (int, float))
                or not math.isfinite(v) for v in coordinate
            ):
                if points and points[-1] is not None:
                    points.append(None)
                continue
            points.append(coordinate)
        if points:
            parts.append(points)
    # Each observed XYZ is stored once, not repeated in both samples and edges.
    return {"parts": parts}


def controls_from_definition(definition):
    constraints = ("mandatory_edges", "forbidden_edges", "road_type_preferences")
    if any(definition.get(k) for k in constraints) or any(
        edge.get(k) for window in definition.get("definitions", [])
        for edge in window.get("ordered_segments", []) for k in constraints
    ):
        return []
    products = definition.get("products", [])
    windows = definition.get("definitions", [])
    if not products or len(products) != len(windows):
        return []
    result = []
    for product, window in zip(products, windows):
        controls = product.get("controls", [])
        if len(controls) < 2 or product.get("mode") == "facility_unavailable":
            return []
        result.append({
            "source_part": window["source_part"],
            "coordinates": [c["coordinate"][:2] for c in controls],
        })
    return result


@locked_cache
def prepare(database, cache, source_map=None, source_root=None, id_field=None):
    """Read verified original lines once; resume by evidence and definition hash."""
    if Path(database).resolve() == Path(cache).resolve():
        raise ValueError("cache must differ from the input database")
    store = CityStore(database, initialize=False)
    db = connect(cache)
    counts = {"prepared": 0, "reused": 0, "missing_controls": 0}
    mapping = source_map or {}
    prior = db.execute("SELECT value FROM settings WHERE key='prepare'").fetchone()
    if id_field is None:
        id_field = json.loads(prior[0]).get("id_field", "topRouteId") if prior else "topRouteId"
    settings = json.dumps({"version": VERSION, "id_field": id_field}, sort_keys=True)
    if prior and prior[0] != settings:
        store.db.close()
        db.close()
        raise ValueError("cache preparation settings changed; use another cache")
    db.execute("INSERT OR REPLACE INTO settings VALUES('prepare',?)", (settings,))
    db.commit()
    from .business_source import SourceRecords
    originals = SourceRecords(store, source_map=mapping, source_root=source_root)
    try:
        sources = originals.sources
        # The existing unique(source_id,source_offset) index permits sequential
        # gzip access without sorting all routes or seeking backwards per record.
        rows = (row for source_id in sources for row in store.db.execute(
            "SELECT id,source_id,source_offset,content_sha256,definition,state FROM routes WHERE source_id=? ORDER BY source_offset", (source_id,)
        ))
        for row in rows:
            prior = db.execute("SELECT source_sha,definition_sha FROM prepared WHERE route_id=?", (row["id"],)).fetchone()
            sha = digest(row["definition"])
            reused = prior and prior["source_sha"] == row["content_sha256"] and prior["definition_sha"] == sha
            complete = db.execute("SELECT source_sha FROM source_records WHERE route_id=?", (row["id"],)).fetchone()
            if reused and complete and complete[0] == row["content_sha256"]:
                counts["reused"] += 1
                continue
            try:
                record = originals.get(row)
            except (json.JSONDecodeError, UnicodeDecodeError):
                if row["state"] != "invalid":
                    raise
                record = None
            if isinstance(record, dict):
                try:
                    payload = pack(record)
                except (ValueError, TypeError):
                    if row["state"] != "invalid":
                        raise
                else:
                    db.execute("INSERT OR REPLACE INTO source_records VALUES(?,?,?)", (row["id"], row["content_sha256"], payload))
            business = record.get(id_field) if isinstance(record, dict) else None
            invalid_id = isinstance(business, bool) or not isinstance(business, (str, int)) or business == ""
            if invalid_id and row["state"] != "invalid":
                raise ValueError(f"missing original {id_field}: route {row['id']}")
            if invalid_id:
                business = None
                counts["invalid_records_without_id"] = counts.get("invalid_records_without_id", 0) + 1
            if reused:
                old = db.execute("SELECT business_id FROM prepared WHERE route_id=?", (row["id"],)).fetchone()
                if json.loads(old[0]) != business:
                    raise ValueError(f"prepare business ID evidence mismatch: route {row['id']}")
                counts["reused"] += 1
                if counts["reused"] % 200 == 0:
                    db.commit()
                continue
            controls = controls_from_definition(unpack(row["definition"]) or {})
            if not controls:
                counts["missing_controls"] += 1
            db.execute("INSERT OR REPLACE INTO prepared VALUES(?,?,?,?,?,?)", (
                row["id"], row["content_sha256"], sha, json.dumps(business),
                pack(controls), pack(observed_heights(record) if row["state"] != "invalid" else {"samples": [], "segments": []}),
            ))
            counts["prepared"] += 1
            if counts["prepared"] % 200 == 0:
                db.commit()
        db.commit()
        return counts
    finally:
        originals.close()
        store.db.close()
        db.close()


def verified_prepared(db, row, require_record=False):
    item = db.execute("SELECT * FROM prepared WHERE route_id=?", (row["id"],)).fetchone()
    if item is None or item["source_sha"] != row["content_sha256"]:
        raise ValueError(f"prepare cache missing or stale: route {row['id']}")
    if require_record:
        from .business_source import cached_record
        if cached_record(db, row) is None:
            raise ValueError(f"complete prepare cache missing: route {row['id']}; rerun prepare")
    return item


class BusinessLookup:
    """Constant-memory business IDs for normal delivery from a prepared cache."""
    def __init__(self, database, cache):
        self.db = sqlite3.connect(Path(cache).resolve().as_uri() + "?mode=ro", uri=True)
        try:
            self.db.execute("ATTACH DATABASE ? AS evidence", (Path(database).resolve().as_uri() + "?mode=ro",))
        except BaseException:
            self.db.close()
            raise

    def get(self, identifier):
        row = self.db.execute("SELECT p.business_id FROM prepared p JOIN evidence.routes r ON p.route_id=r.id AND p.source_sha=r.content_sha256 WHERE p.route_id=?", (identifier,)).fetchone()
        if row is None:
            raise ValueError(f"business mapping missing or stale: route {identifier}")
        return json.loads(row[0])

    def close(self):
        self.db.close()
