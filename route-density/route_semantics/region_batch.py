"""Sequential region queue with checked completion stamps and resumable work."""
from contextlib import closing
import fcntl
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import time

from .source_io import existing_file, open_text, resolve_original

VERSION = "region-queue-1"
PATHS = {"database", "cache", "existing_output", "output_dir", "source_root", "dem_dir", "osm"}
OPTIONS = {"name", "enabled", "mode", "id_field", "source_map", "original_match_m",
           "business_fields", "expanded_match_m", "height_gap_m", "smooth_estimates", "graph_version", "url", "workers", "max_inflight", "limit"}


def write_state(path, state):
    temporary = path.with_name(path.name + ".next")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def load_regions(path):
    path = Path(path).resolve()
    with open_text(path) as stream:
        document = json.load(stream)
    if not isinstance(document, dict) or set(document) - {"version", "defaults", "regions"}:
        raise ValueError("expected region list object: version/defaults/regions")
    if document.get("version", 1) != 1 or not isinstance(document.get("regions"), list):
        raise ValueError("unsupported region-list version or missing regions")
    defaults = document.get("defaults", {})
    if not isinstance(defaults, dict):
        raise ValueError("region defaults must be an object")
    regions = []
    names, caches, outputs = set(), set(), set()
    def absolute(value):
        return str((path.parent / value).resolve())
    for entry in document["regions"]:
        if not isinstance(entry, dict):
            raise ValueError("each region must be an object")
        region = {**defaults, **entry}
        if set(region) - PATHS - OPTIONS:
            raise ValueError("unknown region-list field: " + str(sorted(set(region)-PATHS-OPTIONS)))
        name = region.get("name")
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError("region names must be nonempty and unique")
        names.add(name)
        for field in ("enabled", "smooth_estimates"):
            if type(region.get(field, True)) is not bool:
                raise ValueError(f"region {field} must be boolean")
        region.setdefault("mode", "upgrade")
        if region["mode"] not in ("upgrade", "replay"):
            raise ValueError("region mode must be upgrade or replay")
        for field, maximum in (("original_match_m", 100), ("expanded_match_m", 100), ("height_gap_m", 300)):
            if field in region and (type(region[field]) not in (int, float) or not math.isfinite(region[field]) or not 0 <= region[field] <= maximum):
                raise ValueError(f"invalid region {field}")
        for field, minimum, maximum in (("workers", 1, 128), ("max_inflight", 1, 128), ("limit", 0, 2**63-1)):
            if field in region and (type(region[field]) is not int or not minimum <= region[field] <= maximum):
                raise ValueError(f"invalid region {field}")
        required = {"database", "cache"} | ({"existing_output", "output_dir"} if region["mode"] == "upgrade" else {"graph_version"})
        if not required.issubset(region):
            raise ValueError("region missing fields: " + str(sorted(required-set(region))))
        if region["mode"] == "replay" and (not isinstance(region["graph_version"], str) or not region["graph_version"].strip()):
            raise ValueError("replay regions require a nonempty graph_version")
        for field in PATHS & region.keys():
            if not isinstance(region[field], str) or not region[field]:
                raise ValueError("region paths must be nonempty strings")
            region[field] = absolute(region[field])
        from .business_source import load_fields
        region["business_fields"] = load_fields(region.get("business_fields"), path.parent)
        mapping = region.get("source_map", {})
        if isinstance(mapping, str):
            with open_text(absolute(mapping)) as stream:
                mapping = json.load(stream)
        if not isinstance(mapping, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in mapping.items()):
            raise ValueError("source_map must map stored paths to actual paths")
        region["source_map"] = {k: absolute(v) for k, v in mapping.items()}
        if region["cache"] in caches:
            raise ValueError("regions must have independent cache databases")
        caches.add(region["cache"])
        if "output_dir" in region:
            if region["output_dir"] in outputs or region["output_dir"] == region.get("existing_output"):
                raise ValueError("regions must have separate new output directories")
            outputs.add(region["output_dir"])
        regions.append(region)
    if caches & {r["database"] for r in regions}:
        raise ValueError("region cache must not overwrite any source database")
    if outputs & {r.get("existing_output") for r in regions}:
        raise ValueError("region output must not overwrite another region's input")
    from .path_safety import ARTIFACTS, protect_directory, protect_outputs
    protected_inputs = [r["database"] for r in regions]
    for item in regions:
        if item.get("existing_output"):
            protected_inputs.extend(Path(item["existing_output"]) / (name + suffix)
                                    for name in ARTIFACTS for suffix in ("", ".gz"))
    protect_outputs(protected_inputs, (r["cache"] for r in regions))
    for item in regions:
        if item.get("output_dir"):
            protect_directory(protected_inputs + [r["cache"] for r in regions], item["output_dir"])
    return regions


def stamp(path):
    path = Path(path)
    if not path.is_file():
        return [str(path), None]
    stat = path.stat()
    return [str(path), stat.st_size, stat.st_mtime_ns]


def input_fingerprint(region):
    files = [stamp(region["database"]), stamp(region["database"] + "-wal")]
    if region["mode"] == "upgrade":
        for name in ("routes.geojson", "routes.ndjson", "report.json", "run-state.json", "decisions.csv", "selected_routes.ndjson"):
            actual = existing_file(region["existing_output"], name, required=False)
            files.append(stamp(actual or Path(region["existing_output"])/name))
    # Changes to original gzip files or local elevation tiles trigger rechecking,
    # without hashing/decompressing entire provincial datasets on each resume.
    with closing(sqlite3.connect(Path(region["database"]).as_uri()+"?mode=ro", uri=True)) as db:
        for (original,) in db.execute("SELECT path FROM sources ORDER BY id"):
            files.append(stamp(resolve_original(original, region["source_map"], region.get("source_root"))))
    if region.get("osm"):
        files.append(stamp(region["osm"]))
    if region.get("dem_dir"):
        files.extend(stamp(p) for p in sorted(Path(region["dem_dir"]).rglob("*")) if p.is_file())
    from .ordered_elevation import VERSION as height_version
    algorithm = height_version if region["mode"] == "upgrade" else None
    from .business_routes import VERSION as business_version
    return hashlib.sha256(json.dumps([VERSION, algorithm, business_version, region, files], sort_keys=True).encode()).hexdigest()


def output_stamp(region):
    if region["mode"] == "replay":
        return [stamp(region["cache"]), stamp(region["cache"] + "-wal")]
    root = Path(region["output_dir"])
    state = root / "run-state.json"
    try:
        succeeded = state.is_file() and json.loads(state.read_text()).get("state") == "succeeded"
    except (OSError, ValueError):
        succeeded = False
    if not succeeded:
        return None
    files = [root/name for name in ("routes.geojson", "routes.ndjson", "report.json", "run-state.json", "decisions.csv", "selected_routes.ndjson")]
    if not all(p.is_file() for p in files[:4]):
        return None
    return [stamp(p) for p in files]


def execute(region):
    from .incremental_store import prepare
    prepared = prepare(region["database"], region["cache"], region["source_map"], region.get("source_root"), region.get("id_field"))
    if region["mode"] == "upgrade":
        from .incremental_export import upgrade
        result = upgrade(region["database"], region["cache"], region["existing_output"], region["output_dir"], region.get("dem_dir"), region.get("osm"), region.get("original_match_m", 20), region.get("expanded_match_m", 80), region.get("height_gap_m", 100), smooth_estimates=region.get("smooth_estimates", True), business_fields=region.get("business_fields"))
    else:
        from .control_replay import run
        result = run(region["database"], region["cache"], region["graph_version"], region.get("url", "http://127.0.0.1:18989"), region.get("workers", 8), region.get("max_inflight"), region.get("limit", 0))
    return {"prepare": prepared, "result": result}


def run_regions(regions_list, state_file=None, stop_on_error=False, force=False):
    path = Path(regions_list).resolve()
    regions = load_regions(path)
    state_path = Path(state_file).resolve() if state_file else path.with_name(path.name+".state.json")
    if state_path == path:
        raise ValueError("state file must not replace region list")
    protected = {str(path)}
    for region in regions:
        for name in ("database", "cache"):
            protected.update(region[name]+suffix for suffix in ("", "-wal", "-shm", ".runner.lock", ".lock"))
        for name in ("existing_output", "output_dir"):
            if region.get(name):
                protected.update(str(Path(region[name])/file) for file in ("run-state.json", "report.json", "routes.geojson", "routes.geojson.gz", "routes.ndjson", "routes.ndjson.gz", "routes.next.ndjson", "decisions.csv", "decisions.csv.gz", "selected_routes.ndjson", "selected_routes.ndjson.gz"))
    protected.update(str(Path(region[name]) / (file + suffix))
                     for region in regions for name in ("existing_output", "output_dir") if region.get(name)
                     for file in ("report.json", "run-state.json", "delivery.lock", "elevation-cache.sqlite3")
                     for suffix in ("", ".gz", "-wal", "-shm"))
    if any(str(state_path) + suffix in protected for suffix in ("", ".next", ".lock")):
        raise ValueError("state file must not replace a database")
    state_path.parent.mkdir(parents=True, exist_ok=True)
    with state_path.with_name(state_path.name+".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = json.loads(state_path.read_text()) if state_path.is_file() else {"version": VERSION, "regions": {}}
        if state.get("version") != VERSION:
            raise ValueError("unsupported region state version")
        summary = {"processed": 0, "reused": 0, "failed": 0, "disabled": 0}
        state.update(state="running", manifest=str(path), order=[r["name"] for r in regions])
        for region in regions:
            state["regions"].setdefault(region["name"], {"state": "pending" if region.get("enabled", True) else "disabled"})
        write_state(state_path, state)
        partial = False
        for region in regions:
            name = region["name"]
            if not region.get("enabled", True):
                summary["disabled"] += 1
                continue
            previous = state["regions"].get(name, {})
            fingerprint = None
            try:
                fingerprint = input_fingerprint(region)
                if not force and previous.get("state") == "succeeded" and previous.get("fingerprint") == fingerprint and previous.get("outputs") == output_stamp(region) and previous.get("outputs") is not None:
                    summary["reused"] += 1
                    print("REGION_REUSED", name, flush=True)
                    continue
                state["current_region"] = name
                state["regions"][name] = {"state": "running", "fingerprint": fingerprint, "started": time.time()}
                write_state(state_path, state)
                print("REGION_STARTED", name, flush=True)
                result = execute(region)
                is_partial = result["result"].get("state") == "batch_finished"
                partial |= is_partial
                state["regions"][name].update(state="batch_finished" if is_partial else "succeeded", result=result, outputs=output_stamp(region), finished=time.time())
                summary["processed"] += 1
                print("REGION_FINISHED", name, state["regions"][name]["state"], flush=True)
            except BaseException as error:
                state["regions"][name] = {"state": "interrupted" if isinstance(error, KeyboardInterrupt) else "failed", "fingerprint": fingerprint, "error_type": type(error).__name__, "error": str(error)[:1000], "finished": time.time()}
                summary["failed"] += 1
                print("REGION_FAILED", name, type(error).__name__, str(error)[:300], flush=True)
                if not isinstance(error, Exception):
                    state.update(state="interrupted", summary=summary)
                    write_state(state_path, state)
                    raise
                if stop_on_error:
                    break
            finally:
                write_state(state_path, state)
        state.update(state="failed" if summary["failed"] else "incomplete" if partial else "succeeded", summary=summary, current_region=None)
        write_state(state_path, state)
        return {"state": state["state"], **summary, "state_file": str(state_path)}
