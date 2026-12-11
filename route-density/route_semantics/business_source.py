"""Verified complete business records, with bounded plain/gzip source readers."""
from collections import OrderedDict
import hashlib
import json
from pathlib import Path
import sqlite3

from .city_store import pack, unpack
from .source_io import open_binary, open_text, resolve_original

MAX_RECORD = 32 * 1024 * 1024
NAMESPACE = "_route_density"


def load_fields(value, base=None):
    if value is None:
        return None
    if isinstance(value, (str, Path)):
        path = Path(value)
        if base is not None:
            path = Path(base) / path
        with open_text(path) as stream:
            value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError("business fields must be an object or a JSON path")
    return value


def cached_record(db, row, table="source_records"):
    if table not in ("source_records", "route_records"):
        raise ValueError("unsupported record table")
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    if not exists:
        return None
    item = db.execute(f"SELECT source_sha,record FROM {table} WHERE route_id=?", (row["id"],)).fetchone()
    if item is None:
        return None
    if item[0] != row["content_sha256"]:
        raise ValueError(f"complete source record evidence mismatch: route {row['id']}")
    record = unpack(item[1])
    if not isinstance(record, dict):
        raise ValueError(f"complete source record is not an object: route {row['id']}")
    return record


class SourceRecords:
    """Main-store records first; optional prepared cache; verified originals last."""
    def __init__(self, store, cache=None, source_map=None, source_root=None):
        self.store = store
        self.cache = None
        self.handles = OrderedDict()
        self.mapping = source_map or {}
        self.source_root = source_root
        self.sources = dict(store.db.execute("SELECT id,path FROM sources"))
        self.id_field = "topRouteId"
        if cache is not None:
            self.cache = sqlite3.connect(Path(cache).resolve().as_uri() + "?mode=ro", uri=True)
            self.cache.row_factory = sqlite3.Row
            try:
                setting = self.cache.execute("SELECT value FROM settings WHERE key='prepare'").fetchone()
                if setting:
                    self.id_field = json.loads(setting[0]).get("id_field", self.id_field)
            except BaseException:
                self.close()
                raise

    def original(self, row):
        original = self.sources.get(row["source_id"])
        if original is None:
            raise ValueError(f"original source mapping missing: route {row['id']}")
        if self.source_root and original not in self.mapping:
            name = Path(original).name
            if sum(Path(p).name == name for p in self.sources.values()) != 1:
                raise ValueError("ambiguous original basename; use --source-map")
        actual = resolve_original(original, self.mapping, self.source_root)
        if not actual.is_file():
            raise FileNotFoundError(f"complete business source missing for route {row['id']}: {actual}; prepare with --source-map/--source-root or restore the original file")
        key = str(actual.resolve())
        if key not in self.handles:
            if len(self.handles) >= 8:
                _, handle = self.handles.popitem(last=False)
                handle.close()
            self.handles[key] = open_binary(actual)
        handle = self.handles[key]
        self.handles.move_to_end(key)
        handle.seek(row["source_offset"])
        raw = handle.readline(MAX_RECORD + 1)
        if len(raw) > MAX_RECORD or hashlib.sha256(raw).hexdigest() != row["content_sha256"]:
            raise ValueError(f"source record mismatch: route {row['id']}")
        return json.loads(raw)

    def get(self, row):
        if self.cache is not None:
            # A requested cache must contain verified complete records, not just IDs.
            from .incremental_store import verified_prepared
            verified_prepared(self.cache, row)
            record = cached_record(self.cache, row)
            if record is None:
                raise ValueError(f"complete prepare cache missing: route {row['id']}; rerun prepare")
            return record
        # An explicit relocation is an instruction to verify that file, not a
        # fallback hint. Archived records must not hide changed source evidence.
        if self.source_root is not None or self.sources.get(row["source_id"]) in self.mapping:
            return self.original(row)
        record = cached_record(self.store.db, row, "route_records")
        return record if record is not None else self.original(row)

    def business_id(self, record, row):
        value = record.get(self.id_field)
        if isinstance(value, bool) or not isinstance(value, (str, int)) or value == "":
            raise ValueError(f"missing original {self.id_field}: route {row['id']}")
        return value

    def close(self):
        for handle in self.handles.values():
            handle.close()
        self.handles.clear()
        if self.cache is not None:
            self.cache.close()
            self.cache = None


def build_business_record(record, parts, kind, row, field_map=None):
    from .business_routes import VERSION, build_record
    if NAMESPACE in record:
        raise ValueError(f"business schema namespace conflict: {NAMESPACE}")
    result = build_record(record, parts, kind, field_map=field_map)
    if NAMESPACE in result:
        raise ValueError(f"business schema namespace conflict: {NAMESPACE}")
    result[NAMESPACE] = {
        "internal_route_id": row["id"], "geometry_kind": kind,
        "source_sha256": row["content_sha256"], "business_routes_version": VERSION,
    }
    return result
