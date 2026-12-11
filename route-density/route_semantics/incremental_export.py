"""Enrich completed exports without repeating routing, density or selection."""
from collections import Counter
import csv
import fcntl
import json
import math
from pathlib import Path
import time

from .city_store import CityStore, unpack
from .elevation_cache import ElevationCache, ObservedElevation, interpolate_short_gaps
from .geojson_stream import features
from .incremental_store import connect, verified_prepared, locked_cache
from .source_io import existing_file, open_text
from .ordered_elevation import aligned_parts, OrderedElevation, smooth_transfer, VERSION as HEIGHT_VERSION


@locked_cache
def upgrade(database, cache, existing_output, output_dir, dem_dir=None,
            osm=None, maximum_distance=20, expanded_distance=80, maximum_gap=100,
            smooth_estimates=True, business_fields=None):
    if not math.isfinite(maximum_distance) or not 0 <= maximum_distance <= 100:
        raise ValueError("original elevation matching distance must be 0..100 metres")
    if not math.isfinite(expanded_distance) or not 0 <= expanded_distance <= 100:
        raise ValueError("expanded matching distance must be 0..100 metres")
    if not math.isfinite(maximum_gap) or not 0 <= maximum_gap <= 300:
        raise ValueError("height interpolation gap must be 0..300 metres")
    expanded_distance = max(maximum_distance, expanded_distance)
    source = Path(existing_output).resolve()
    root = Path(output_dir).resolve()
    if source == root:
        raise ValueError("use a separate upgrade output directory")
    if Path(database).resolve() == Path(cache).resolve():
        raise ValueError("cache must differ from source database")
    from .path_safety import protect_directory
    protect_directory((database, cache), root)
    root.mkdir(parents=True, exist_ok=True)
    if (root / "elevation-cache.sqlite3").resolve() in (Path(database).resolve(), Path(cache).resolve()):
        raise ValueError("elevation cache must differ from source and prepared cache")
    output_lock = (root / "delivery.lock").open("a")
    try:
        fcntl.flock(output_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BaseException:
        output_lock.close()
        raise
    from .delivery import write_run_state
    began = time.monotonic()
    write_run_state(root, "running", source_output=str(source), routing_requests=0)
    store = None
    db = None
    elevations = None
    originals = None
    record_stream = None
    counts = Counter({k: 0 for k in (
        "routes", "xyz_routes", "xy_routes", "original_points", "osm_points",
        "dem_points", "existing_points", "missing_points", "decision_rows",
        "strict_missing_points", "original_expanded_points", "interpolated_points",
        "height_conflict_points", "original_direct_points", "original_ordered_points",
        "smooth_estimated_points", "smooth_estimated_routes", "estimated_conflict_points",
    )})
    try:
        store = CityStore(database, initialize=False)
        db = connect(cache)
        from .business_source import SourceRecords, build_business_record
        originals = SourceRecords(store, cache)
        state_path = existing_file(source, "run-state.json")
        with open_text(state_path) as stream:
            old_state = json.load(stream)
        if old_state.get("state") != "succeeded":
            raise ValueError("existing export has no succeeded run-state")
        with open_text(existing_file(source, "report.json")) as stream:
            prior_report = json.load(stream)
        if prior_report.get("total") is not None and store.db.execute("SELECT count(*) FROM routes").fetchone()[0] != prior_report["total"]:
            raise ValueError("existing result and input database route sets differ")
        elevations = ElevationCache(root / "elevation-cache.sqlite3", dem_dir)
        if osm:
            elevations.import_osm(osm)
        # This disk-backed set also prevents duplicate IDs in huge collections.
        db.execute("CREATE TEMP TABLE exported_ids(id INTEGER PRIMARY KEY, kind TEXT)")
        temporary = root / "routes.next.geojson"
        record_stream = (root / "routes.next.ndjson").open("w", encoding="utf-8")
        with temporary.open("w", encoding="utf-8") as stream:
            stream.write('{"type":"FeatureCollection","features":[')
            for feature in features(existing_file(source, "routes.geojson")):
                props = feature.get("properties", {})
                rid = props.get("route_id")
                if type(rid) is not int:
                    raise ValueError("GeoJSON route_id must be a database integer")
                row = store.db.execute(
                    "SELECT id,content_sha256,parts,rebuilt,state,graph_version,algorithm_version FROM routes WHERE id=?", (rid,)
                ).fetchone()
                if row is None or props.get("source_sha256") != row["content_sha256"]:
                    raise ValueError(f"GeoJSON/database evidence mismatch: route {rid}")
                prepared = verified_prepared(db, row)
                if json.loads(prepared["business_id"]) is None:
                    raise ValueError("selected route has no original business ID")
                kind = props.get("geometry_kind")
                if kind not in ("original", "rebuilt"):
                    raise ValueError("unsupported selected geometry kind")
                db.execute("INSERT INTO exported_ids VALUES(?,?)", (rid, kind))
                if kind == "rebuilt" and (
                    props.get("road_graph_version") != row["graph_version"]
                    or props.get("algorithm_version") != row["algorithm_version"]
                ):
                    raise ValueError(f"reconstruction version changed: route {rid}")
                geometry = feature.get("geometry", {})
                if geometry.get("type") != "MultiLineString":
                    raise ValueError("expected MultiLineString geometry")
                parts = geometry.get("coordinates", [])
                stored = unpack(row["parts"] if kind == "original" else row["rebuilt"])
                # Existing selections are reusable only for the exact same XY geometry.
                if not stored or len(parts) != len(stored) or any(
                    len(a) != len(b) or any(p[:2] != q[:2] for p, q in zip(a, b))
                    for a, b in zip(parts, stored)
                ):
                    raise ValueError(f"selected geometry changed: route {rid}")
                observations = unpack(prepared["elevations"])
                source_parts = unpack(row["parts"])
                aligned = aligned_parts(source_parts, observations)
                observed = {}
                enhanced = []
                missing = False
                for part_index, part in enumerate(parts):
                    ordered = None
                    has_heights = all(len(p) >= 3 and type(p[2]) in (int, float) and math.isfinite(p[2]) for p in part)
                    if (kind == "original" or not has_heights) and aligned is not None and len(parts) == len(aligned):
                        if kind == "original":
                            ordered = [(p[2], "direct") for p in aligned[part_index]]
                        elif 2 <= len(part) <= 10000:
                            ordered = OrderedElevation(aligned[part_index], expanded_distance).transfer(part)
                    heights, methods, protected = [], [], []
                    for point_index, point in enumerate(part):
                        reason = "matched"
                        if kind == "original" and ordered is not None:
                            z, _ = ordered[point_index]
                            origin = "original_direct"
                        elif len(point) >= 3 and type(point[2]) in (int, float) and math.isfinite(point[2]):
                            z, origin = point[2], "existing"
                        elif ordered is not None and ordered[point_index][0] is not None:
                            z, method = ordered[point_index]
                            origin = "original_" + method
                        else:
                            same_part = aligned is not None and len(parts) == len(aligned)
                            sampler_key = part_index if same_part else -1
                            if sampler_key not in observed:
                                evidence = {"parts": [aligned[part_index]]} if same_part else observations
                                observed[sampler_key] = ObservedElevation(evidence, expanded_distance)
                            sampler = observed[sampler_key]
                            z, reason = sampler.lookup(point, maximum_distance)
                            if ordered is not None and ordered[point_index][1] == "conflict":
                                z, reason = None, "conflict"
                            if z is not None:
                                origin = "original"
                            else:
                                counts["strict_missing_points"] += 1
                                origin = "missing"
                                if reason != "conflict" and expanded_distance > maximum_distance:
                                    for radius in sorted(set([min(expanded_distance, max(40, maximum_distance)), expanded_distance])):
                                        z, reason = sampler.lookup(point, radius)
                                        if z is not None:
                                            origin = "original_expanded"
                                            break
                                        if reason == "conflict":
                                            break
                        heights.append(z)
                        methods.append(origin)
                        protected.append(reason == "conflict")
                    for index in interpolate_short_gaps(part, heights, protected, maximum_gap):
                        methods[index] = "interpolated"
                    # Apply offline sources before deciding whether the explicit
                    # same-part smooth estimate is needed. Complete observed
                    # parts are never smoothed or replaced by this fallback.
                    for i, point in enumerate(part):
                        if heights[i] is None and not protected[i]:
                            heights[i], methods[i] = elevations.sample(point)
                    if (smooth_estimates and kind == "rebuilt" and aligned is not None
                            and len(parts) == len(aligned) and any(z is None for z in heights)):
                        estimate = smooth_transfer(aligned[part_index], part)
                        if estimate is not None:
                            heights, detail = estimate
                            methods = ["smooth_estimated"] * len(part)
                            props.setdefault("elevation_estimates", []).append({
                                "part_index": part_index, **detail,
                            })
                    result = []
                    for i, point in enumerate(part):
                        if heights[i] is None:
                            methods[i] = "missing"
                        counts[methods[i] + "_points"] += 1
                        counts["estimated_conflict_points" if methods[i] == "smooth_estimated" else "height_conflict_points"] += int(protected[i])
                        result.append([*point[:2], heights[i]] if heights[i] is not None else point[:2])
                        missing |= heights[i] is None
                    enhanced.append(result)
                # A feature is consistently XYZ or XY; never invent a third value.
                geometry["coordinates"] = (
                    [[p[:2] for p in part] for part in parts] if missing else enhanced
                )
                if missing:
                    # No estimated XYZ is delivered when any part remains XY.
                    props.pop("elevation_estimates", None)
                counts["smooth_estimated_routes"] += int(bool(props.get("elevation_estimates")))
                original = originals.get(row)
                identifier = originals.business_id(original, row)
                if identifier != json.loads(prepared["business_id"]):
                    raise ValueError(f"original business ID/cache evidence mismatch: route {rid}")
                if "routeid" in props and props["routeid"] != identifier:
                    raise ValueError(f"existing original business ID mismatch: route {rid}")
                props["routeid"] = identifier
                full = build_business_record(original, geometry["coordinates"], kind, row, business_fields)
                props["route_metrics"] = full["route_metrics"]
                json.dump(full, record_stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                record_stream.write("\n")
                counts["xy_routes" if missing else "xyz_routes"] += 1
                if counts["routes"]:
                    stream.write(",")
                json.dump(feature, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                counts["routes"] += 1
                if counts["routes"] % 200 == 0:
                    elevations.db.commit()
                    db.commit()
            stream.write("]}")
        record_stream.close()
        if counts["routes"] != prior_report.get("exported_routes"):
            raise ValueError("existing report/GeoJSON route count mismatch")
        # All-route CSV mappings are streamed; no giant in-memory ID dictionary.
        decisions_path = existing_file(source, "decisions.csv", required=False)
        if decisions_path:
            db.execute("CREATE TEMP TABLE decision_ids(id INTEGER PRIMARY KEY)")
            with open_text(decisions_path, newline="") as src, (root / "decisions.next.csv").open("w", encoding="utf-8-sig", newline="") as dst:
                reader = csv.DictReader(src)
                fields = list(reader.fieldnames or [])
                if not {"route_id", "selected", "geometry_kind"}.issubset(fields):
                    raise ValueError("decisions.csv lacks required decision fields")
                if "routeid" not in fields:
                    fields.append("routeid")
                writer = csv.DictWriter(dst, fieldnames=fields)
                writer.writeheader()
                for record in reader:
                    db.execute("INSERT INTO decision_ids VALUES(?)", (int(record["route_id"]),))
                    row = store.db.execute("SELECT id,content_sha256 FROM routes WHERE id=?", (int(record["route_id"]),)).fetchone()
                    if row is None:
                        raise ValueError("decision route missing")
                    prepared = verified_prepared(db, row)
                    record["routeid"] = json.loads(prepared["business_id"])
                    writer.writerow(record)
                    selected = int(record["selected"])
                    exported = db.execute("SELECT kind FROM exported_ids WHERE id=?", (int(record["route_id"]),)).fetchone()
                    if selected not in (0, 1) or bool(selected) != bool(exported):
                        raise ValueError("existing decisions and GeoJSON selection differ")
                    if selected and record["geometry_kind"] != exported[0]:
                        raise ValueError("existing decision geometry kind differs")
                    counts["decision_rows"] += 1
            if prior_report.get("total") is not None and counts["decision_rows"] != prior_report["total"]:
                raise ValueError("existing decision count differs from report")
        ndjson = existing_file(source, "selected_routes.ndjson", required=False)
        if ndjson:
            db.execute("CREATE TEMP TABLE selected_ids(id INTEGER PRIMARY KEY)")
            with open_text(ndjson) as src, (root / "selected_routes.next.ndjson").open("w", encoding="utf-8") as dst:
                for line in src:
                    record = json.loads(line)
                    if not db.execute("SELECT 1 FROM exported_ids WHERE id=?", (record["route_id"],)).fetchone():
                        raise ValueError("selected NDJSON and GeoJSON differ")
                    db.execute("INSERT INTO selected_ids VALUES(?)", (record["route_id"],))
                    row = store.db.execute("SELECT id,content_sha256 FROM routes WHERE id=?", (record["route_id"],)).fetchone()
                    if row is None:
                        raise ValueError("selected route missing")
                    record["routeid"] = json.loads(verified_prepared(db, row)["business_id"])
                    dst.write(json.dumps(record, ensure_ascii=False) + "\n")
            if db.execute("SELECT count(*) FROM selected_ids").fetchone()[0] != counts["routes"]:
                raise ValueError("selected NDJSON route count differs")
        # Publish only after every evidence/selection check has completed.
        if decisions_path:
            (root / "decisions.next.csv").replace(root / "decisions.csv")
        if ndjson:
            (root / "selected_routes.next.ndjson").replace(root / "selected_routes.ndjson")
        (root / "routes.next.ndjson").replace(root / "routes.ndjson")
        temporary.replace(root / "routes.geojson")
        artifacts = [name for name in (
            "routes.geojson", "routes.ndjson", "decisions.csv", "selected_routes.ndjson", "elevation-cache.sqlite3",
        ) if (root / name).is_file()] + ["report.json", "run-state.json"]
        report = {**prior_report, "artifacts": artifacts, "enrichment": {
            **dict(counts), "height_transfer_version": HEIGHT_VERSION, "routing_requests": 0, "reused_stage2": True,
            "selection_reused": True, "elapsed_s": time.monotonic() - began,
            "original_height_match_m": maximum_distance,
            "expanded_height_match_m": expanded_distance,
            "maximum_height_gap_m": maximum_gap,
            "smooth_estimates_enabled": smooth_estimates,
            "smooth_estimate_maximum_radius_m": 500 if smooth_estimates else None,
            "smooth_estimate_maximum_slope": 0.3 if smooth_estimates else None,
            "smooth_estimate_policy": "estimated only; same verified part; observed complete parts unchanged",
            "interpolation_maximum_slope": 0.3,
            "interpolation_maximum_height_change_m": 20,
            "height_units": "metres; source vertical datum must be checked by operator",
            "missing_policy": "entire feature remains XY when any height is unresolved",
            "source_output": str(source),
        }}
        (root / "report.next.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
        (root / "report.next.json").replace(root / "report.json")
        write_run_state(root, "succeeded", routing_requests=0, elapsed_s=time.monotonic() - began)
        return report["enrichment"]
    except BaseException as exc:
        write_run_state(root, "failed", error_type=type(exc).__name__, error=str(exc)[:1000])
        raise
    finally:
        if record_stream is not None:
            record_stream.close()
        if originals is not None:
            originals.close()
        if elevations:
            elevations.close()
        if db:
            db.close()
        if store:
            store.db.close()
        output_lock.close()
