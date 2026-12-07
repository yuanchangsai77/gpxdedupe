"""Bounded parallel replay of stored controls; one plan per window, no retries."""
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import hashlib
import json
from pathlib import Path
import sqlite3
import threading
import time
from urllib.error import HTTPError, URLError

from .adapters import GraphHopperAdapter
from .city_pipeline import windows
from .city_store import CityStore, pack, unpack
from .failure_diagnosis import diagnose
from .geometry import distance
from .incremental_store import connect, verified_prepared, locked_cache
from .sparse_routing import quality, stable_evidence

VERSION = "stored-controls-one-pass-1"
_local = threading.local()


def replay_key(source_sha, definition_sha, graph):
    return hashlib.sha256(json.dumps([VERSION, source_sha, definition_sha, graph]).encode()).hexdigest()


def one_route(database, identifier, controls, graph, url, adapter_factory):
    began = time.monotonic()
    store = CityStore(database, initialize=False)
    try:
        row = store.db.execute("SELECT parts FROM routes WHERE id=?", (identifier,)).fetchone()
        originals = [(part, segment) for part, points in enumerate(unpack(row[0])) for segment in windows(points)]
    finally:
        store.db.close()
    if len(originals) != len(controls) or any(
        part != control["source_part"] for (part, _), control in zip(originals, controls)
    ):
        return "missing_controls", None, {"reason": "stored window mapping incomplete"}, time.monotonic()-began, 0
    engine_key = (url, graph, id(adapter_factory))
    if getattr(_local, "key", None) != engine_key:
        _local.engine = adapter_factory(url, graph)
        _local.key = engine_key
    engine = _local.engine
    output, products = {}, []
    state = "candidate"
    requests = 0
    planning = validation = 0.0
    for (part, reference), control in zip(originals, controls):
        if requests >= 64 or time.monotonic()-began > 90:
            state = "resource_limited"
            break
        coordinates = control["coordinates"]
        start = time.monotonic()
        requests += 1
        try:
            route = engine.route(coordinates, "foot")
        except (HTTPError, URLError, TimeoutError, ConnectionError, ValueError) as error:
            planning += time.monotonic()-start
            temporary = isinstance(error, (URLError, TimeoutError, ConnectionError)) and not isinstance(error, HTTPError)
            temporary |= isinstance(error, HTTPError) and error.code in (429, 500, 502, 503, 504)
            state = "retryable" if temporary else "failed"
            products.append({"mode": "road_unavailable", "attempts": [{"operation": "stored_controls_once", "status": "failed", "reason": str(error)[:240]}]})
            break
        planning += time.monotonic()-start
        geometry = route["geometry"]["coordinates"]
        start = time.monotonic()
        try:
            passed, metrics, _ = quality(stable_evidence(reference), geometry)
        except ValueError as error:
            validation += time.monotonic()-start
            state = "resource_limited"
            products.append({"mode": "road_unavailable", "attempts": [{"status": "failed", "reason": str(error)}]})
            break
        validation += time.monotonic()-start
        product = {
            "mode": "road_candidate" if passed else "road_unavailable", "metrics": metrics,
            "controls": [{"coordinate": p, "kind": "endpoint" if i in (0, len(coordinates)-1) else "stored_control"} for i, p in enumerate(coordinates)],
            "road_evidence": {"osm_way_ids": route.get("osm_way_ids", []), "directed_edges": route.get("directed_edges", [])},
            "attempts": [{"operation": "stored_controls_once", "status": "accepted_candidate" if passed else "rejected", "control_count": len(coordinates)}],
        }
        diagnosis = diagnose(product)
        product["diagnosis"] = diagnosis
        products.append(product)
        if not passed:
            if not diagnosis["review_preview"]:
                state = "failed"
                break
            state = "review"
        previous = output.setdefault(part, [])
        if previous and distance(previous[-1], geometry[0]) > 0.05:
            state = "failed"
            break
        previous.extend(geometry if not previous else geometry[1:])
    geometry = [output[k] for k in sorted(output)] if state in ("candidate", "review") else None
    payload = {"products": products, "planning_s": planning, "validation_s": validation, "selection_retries": 0}
    return state, geometry, payload, time.monotonic()-began, requests


@locked_cache
def run(database, cache, graph, url="http://127.0.0.1:18989", workers=8,
        max_inflight=None, limit=0, adapter_factory=GraphHopperAdapter):
    if not isinstance(graph, str) or not graph.strip():
        raise ValueError("graph version is required")
    if type(workers) is not int or not 1 <= workers <= 128 or limit < 0:
        raise ValueError("workers must be 1..128; limit must be nonnegative")
    maximum = workers if max_inflight is None else max_inflight
    if type(maximum) is not int or not 1 <= maximum <= 128:
        raise ValueError("max-inflight must be 1..128")
    if Path(database).resolve() == Path(cache).resolve():
        raise ValueError("cache must differ from source database")
    store = CityStore(database, initialize=False)
    db = connect(cache)
    counts = {"source_reused": 0, "resume_reused": 0, "planned": 0, "missing_controls": 0, "requests": 0, "max_inflight": 0, "planning_s": 0.0, "validation_s": 0.0, "write_s": 0.0}
    pending = {}
    began = time.monotonic()
    outage = False
    try:
        db.execute("INSERT OR REPLACE INTO settings VALUES('replay_report',?)", (json.dumps({"state": "running", "graph_version": graph, "workers": workers}),))
        db.commit()
        rows = iter(store.db.execute("SELECT id,content_sha256,state,graph_version,algorithm_version,rebuilt IS NOT NULL AS has_geometry FROM routes ORDER BY id"))
        exhausted = False
        with ThreadPoolExecutor(max_workers=workers) as pool:
            while pending or not exhausted:
                while not exhausted and not outage and len(pending) < maximum:
                    try:
                        row = next(rows)
                    except StopIteration:
                        exhausted = True
                        break
                    if limit and counts["planned"]+len(pending) >= limit:
                        exhausted = True
                        break
                    prepared = db.execute("SELECT source_sha,definition_sha,controls FROM prepared WHERE route_id=?", (row["id"],)).fetchone()
                    if prepared is None or prepared["source_sha"] != row["content_sha256"]:
                        raise ValueError(f"prepare cache missing or stale: route {row['id']}")
                    cache_key = replay_key(row["content_sha256"], prepared["definition_sha"], graph)
                    if row["graph_version"] == graph and row["state"] in ("candidate", "review") and row["has_geometry"]:
                        geometry = unpack(store.db.execute("SELECT rebuilt FROM routes WHERE id=?", (row["id"],)).fetchone()[0])
                        if geometry and all(len(part) >= 2 for part in geometry):
                            counts["source_reused"] += 1
                            continue
                    blob = store.db.execute("SELECT definition FROM routes WHERE id=?", (row["id"],)).fetchone()[0]
                    if hashlib.sha256(blob or b"").hexdigest() != prepared["definition_sha"]:
                        raise ValueError("stored controls stale; rerun prepare")
                    prior = db.execute("SELECT cache_key,state FROM replay WHERE route_id=?", (row["id"],)).fetchone()
                    if prior and prior["cache_key"] == cache_key and prior["state"] != "retryable":
                        counts["resume_reused"] += 1
                        continue
                    controls = unpack(prepared["controls"])
                    if not controls:
                        counts["missing_controls"] += 1
                        continue
                    from .fast_geometry import available
                    if not available():
                        raise RuntimeError("build_native_kernel_before_control_replay")
                    future = pool.submit(one_route, database, row["id"], controls, graph, url, adapter_factory)
                    pending[future] = (row["id"], cache_key)
                    counts["max_inflight"] = max(counts["max_inflight"], len(pending))
                if not pending:
                    break
                done, _ = wait(pending, return_when=FIRST_COMPLETED)
                for future in done:
                    identifier, cache_key = pending.pop(future)
                    state, geometry, payload, elapsed, requests = future.result()
                    start = time.monotonic()
                    db.execute("INSERT OR REPLACE INTO replay VALUES(?,?,?,?,?,?,?,?)", (
                        identifier, cache_key, graph, state, pack(geometry) if geometry else None,
                        pack(payload), elapsed, requests,
                    ))
                    db.commit()
                    counts["write_s"] += time.monotonic()-start
                    counts["planning_s"] += payload.get("planning_s", 0)
                    counts["validation_s"] += payload.get("validation_s", 0)
                    counts["requests"] += requests
                    counts["planned"] += 1
                    outage |= state == "retryable"
                if outage:
                    exhausted = True
        counts["elapsed_s"] = time.monotonic()-began
        counts["state"] = "waiting_engine" if outage else "batch_finished" if limit else "finished"
        db.execute("INSERT OR REPLACE INTO settings VALUES('replay_report',?)", (json.dumps(counts),))
        db.commit()
        if outage:
            raise RuntimeError("planning engine unavailable; progress saved; resume with same command")
        return counts
    except BaseException as error:
        counts.update(state="waiting_engine" if outage else "interrupted" if isinstance(error, KeyboardInterrupt) else "failed", error_type=type(error).__name__, error=str(error)[:1000])
        db.execute("INSERT OR REPLACE INTO settings VALUES('replay_report',?)", (json.dumps(counts),))
        db.commit()
        raise
    finally:
        db.close()
        store.db.close()


@locked_cache
def apply(database, cache):
    """Explicitly apply replay results to a stopped working DB, never in upgrade."""
    import fcntl
    from .city_pipeline import display_geometry
    from .incremental_store import digest
    with open(str(database)+".runner.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        store = CityStore(database)
        db = connect(cache)
        changed = 0
        try:
            for replay in db.execute("SELECT * FROM replay ORDER BY route_id"):
                if replay["state"] not in ("candidate", "review") or not replay["geometry"]:
                    continue
                row = store.db.execute("SELECT * FROM routes WHERE id=?", (replay["route_id"],)).fetchone()
                if row is None:
                    raise ValueError("source route missing")
                prepared = verified_prepared(db, row)
                if row["state"] == replay["state"] and row["algorithm_version"] == VERSION and row["graph_version"] == replay["graph_version"] and row["rebuilt"] == replay["geometry"]:
                    continue
                if replay["cache_key"] != replay_key(prepared["source_sha"], prepared["definition_sha"], replay["graph_version"]):
                    raise ValueError("stale replay: prepared controls changed; run replay again")
                if digest(row["definition"]) != prepared["definition_sha"]:
                    raise ValueError("source definition changed; cannot apply cached replay")
                payload = unpack(row["definition"]) or {}
                result = unpack(replay["payload"])
                payload.update(result, algorithm_version=VERSION, road_graph_version=replay["graph_version"])
                payload.pop("extraction_version", None)
                for definition, product in zip(payload.get("definitions", []), result["products"]):
                    definition.update(quality=product.get("metrics"), road_evidence=product.get("road_evidence", {}), status=product["mode"])
                packed = pack(payload)
                geometry = unpack(replay["geometry"])
                with store.db:
                    store.db.execute("UPDATE routes SET state=?,definition=?,rebuilt=?,rebuilt_display=?,graph_version=?,algorithm_version=?,updated=? WHERE id=?", (
                        replay["state"], packed, replay["geometry"], pack(display_geometry(geometry)),
                        replay["graph_version"], VERSION, time.time(), row["id"],
                    ))
                    store.db.execute("INSERT OR REPLACE INTO results VALUES(?,?,?,?,?,?,?)", (
                        row["id"], replay["graph_version"], VERSION, replay["state"], packed, replay["elapsed_s"], time.time(),
                    ))
                    store.link_controls(row["id"], replay["graph_version"], VERSION, result["products"])
                changed += 1
            if changed:
                store.meta("incremental_apply", {"applied": changed, "algorithm": VERSION, "at": time.time(), "failed_replays_preserved": True})
            return {"applied": changed, "failed_replays_do_not_replace_existing_geometry": True}
        finally:
            db.close()
            store.db.close()
