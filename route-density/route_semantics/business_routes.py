"""Lossless business-record projection; no persistence or export integration.

Only explicit ``field_map`` destinations are synchronized. Geometry uses WGS84
XY and optional metre Z; duration mappings are authoritative (invalid/missing
mapped values do not fall back). Otherwise duration uses the original valid
segments' timezone-aware ISO timestamps, including every intermediate point.
"""

from copy import deepcopy
from datetime import datetime
import math
import re

from .business_metrics import (length, vertical_delta, EARTH_RADIUS,
                               ASCENT_THRESHOLD_M, FILTER_FACTOR,
                               VERSION as METRICS_VERSION)

VERSION = "business-routes-2"

_UNITS = {
    "total_distance_m": {"m": 1, "km": 1000},
    "elevation_gain_m": {"m": 1, "km": 1000},
    "elevation_loss_m": {"m": 1, "km": 1000},
    "total_duration_s": {"s": 1, "ms": .001, "min": 60, "h": 3600},
    "average_speed_mps": {"m/s": 1, "km/h": 1 / 3.6},
}
_HEIGHT_KEYS = ("altitude", "elevation", "ele")
_ISO_TIME = re.compile(
    r"\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?"
    r"(?:[Zz]|[+-]\d{2}:?\d{2})\Z"
)


def _finite(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _height(point):
    return next((point[key] for key in _HEIGHT_KEYS
                 if key in point and _finite(point[key])), None)


def _mapping(field_map, source):
    if field_map is None:
        return {}
    if not isinstance(field_map, dict):
        raise TypeError("field_map must be a dict")
    result = {}
    for metric, spec in field_map.items():
        if not isinstance(metric, str) or metric not in _UNITS:
            raise ValueError("unknown metric in field_map")
        if not isinstance(spec, dict) or set(spec) != {"path", "unit"}:
            raise ValueError("each mapping requires exactly path and unit")
        path, unit = spec["path"], spec["unit"]
        if not isinstance(path, str) or not path or any(
            not key or key.strip() != key for key in path.split(".")
        ):
            raise ValueError("mapping path must be a nonempty dotted object path")
        keys = tuple(path.split("."))
        if keys[0] in ("segments", "route_metrics"):
            raise ValueError("mapping path conflicts with protected output fields")
        if not isinstance(unit, str) or unit not in _UNITS[metric]:
            raise ValueError("incompatible mapping unit for " + metric)
        for previous, _ in result.values():
            size = min(len(previous), len(keys))
            if previous[:size] == keys[:size]:
                raise ValueError("mapping paths overlap")
        parent = source
        for key in keys[:-1]:
            if key not in parent:
                parent = {}
            else:
                parent = parent[key]
                if not isinstance(parent, dict):
                    raise ValueError("mapping path crosses non-object metadata")
        if isinstance(parent.get(keys[-1]), (dict, list)):
            raise ValueError("mapping path would replace structured metadata")
        result[metric] = (keys, _UNITS[metric][unit])
    return result


def _mapped_duration(source, mapping):
    keys, factor = mapping["total_duration_s"]
    value = source
    for key in keys:
        if not isinstance(value, dict) or key not in value:
            return None, "mapped_duration_missing"
        value = value[key]
    if not _finite(value) or value < 0:
        return None, "mapped_duration_invalid"
    value = value * factor
    if not _finite(value):
        return None, "mapped_duration_nonfinite"
    return value, None


def _timestamp_duration(segments):
    duration = 0.0
    for segment_index, points in segments:
        times = []
        for point_index, point in enumerate(points):
            raw = point.get("timestamp")
            location = f"segment[{segment_index}].point[{point_index}]"
            if not isinstance(raw, str) or not _ISO_TIME.fullmatch(raw):
                return None, "timestamp_missing_or_not_zoned_iso8601: " + location
            try:
                stamp = datetime.fromisoformat(raw.upper().replace("Z", "+00:00"))
                if stamp.utcoffset() is None:
                    raise ValueError("timezone required")
                if times and stamp < times[-1]:
                    return None, "timestamp_reversed: " + location
                times.append(stamp)
            except (ValueError, OverflowError):
                return None, "timestamp_invalid: " + location
        duration += (times[-1] - times[0]).total_seconds()
    if not _finite(duration):
        return None, "timestamp_duration_nonfinite"
    return duration, None


def _parts(parts):
    if not isinstance(parts, (list, tuple)):
        raise TypeError("parts must be a sequence of final segments")
    for part in parts:
        if not isinstance(part, (list, tuple)) or len(part) < 2:
            raise ValueError("each final part must contain at least two points")
        for point in part:
            if not isinstance(point, (list, tuple)) or len(point) not in (2, 3):
                raise ValueError("final coordinates must be XY or XYZ")
            if (not all(_finite(v) for v in point[:2])
                    or not -180 <= point[0] <= 180 or not -90 <= point[1] <= 90):
                raise ValueError("final XY must be finite WGS84 coordinates")
            # None means unavailable, not sea level. Other invalid Z is rejected.
            if len(point) == 3 and point[2] is not None and not _finite(point[2]):
                raise ValueError("final Z must be finite or None")
    return parts


def build_record(source, parts, kind, field_map=None):
    """Return an independent original-format dict plus auditable SI metrics.

    ``parts`` maps only to source segments with >=2 points. Short segments are
    preserved verbatim but excluded from all metrics. ``original`` requires
    exact ordered XY identity. Rebuilt segments retain observations only under
    the same exact identity check; otherwise the segment-wide point-key union
    is emitted with null values, except final coordinates/elevation. No nearest
    neighbour, interpolation or cross-segment observation transfer is used.

    Existing ``route_metrics``, ambiguous mapping paths and malformed geometry
    raise ValueError rather than silently overwriting data. Missing observations
    yield None and a reason, never an invented zero.
    """
    if not isinstance(source, dict):
        raise TypeError("source must be a dict")
    if "route_metrics" in source:
        raise ValueError("source already contains route_metrics")
    if kind not in ("original", "rebuilt"):
        raise ValueError("kind must be original or rebuilt")
    segments = source.get("segments")
    if not isinstance(segments, list):
        raise TypeError("source.segments must be a list")
    valid = []
    for index, segment in enumerate(segments):
        if not isinstance(segment, dict):
            raise TypeError("source segments must be objects")
        points = segment.get("routePoints", [])
        if not isinstance(points, list) or any(not isinstance(p, dict) for p in points):
            raise TypeError("source routePoints must be a list of objects")
        if len(points) >= 2:
            valid.append((index, points))
    parts = _parts(parts)
    if not valid or len(valid) != len(parts):
        raise ValueError("parts must match the nonempty set of valid source segments")
    mapping = _mapping(field_map, source)
    record = deepcopy(source)
    heights = []
    point_policies = []
    for (index, observed), part in zip(valid, parts):
        aligned = len(observed) == len(part) and all(
            _finite(old.get("longitude")) and _finite(old.get("latitude"))
            and old["longitude"] == new[0] and old["latitude"] == new[1]
            for old, new in zip(observed, part)
        )
        if kind == "original" and not aligned:
            raise ValueError("original geometry must match source XY in exact order")
        keys = set().union(*(point.keys() for point in observed))
        projected = []
        segment_heights = []
        height_sources = []
        for position, coordinate in enumerate(part):
            point = (deepcopy(observed[position]) if aligned
                     else {key: None for key in sorted(keys)})
            point["longitude"], point["latitude"] = coordinate[:2]
            height = coordinate[2] if len(coordinate) == 3 else None
            height_source = "final_geometry" if height is not None else "missing"
            if height is None and aligned:
                height = _height(observed[position])
                if height is not None:
                    height_source = "exact_ordered_source_observation"
            if height is not None and len(coordinate) == 3 and coordinate[2] is not None:
                height_keys = [key for key in _HEIGHT_KEYS if key in point]
                for key in height_keys or ["altitude"]:
                    point[key] = height
            segment_heights.append(height)
            height_sources.append(height_source)
            projected.append(point)
        record["segments"][index]["routePoints"] = projected
        heights.append(segment_heights)
        point_policies.append({
            "segment_index": index,
            "policy": "exact_ordered_passthrough" if aligned else "unmatched_attributes_null",
            "missing_point_attributes": not aligned and bool(keys - {"longitude", "latitude"}),
            "elevation_sources": sorted(set(height_sources)),
        })
    distance = sum(length(part) for part in parts)
    reasons = {}
    gain = loss = None
    if all(height is not None for part in heights for height in part):
        gain = loss = 0.0
        for part in heights:
            part_gain, part_loss = vertical_delta(part)
            gain += part_gain
            loss += part_loss
        if not _finite(gain) or not _finite(loss):
            gain = loss = None
            reasons["elevation_gain_m"] = reasons["elevation_loss_m"] = "nonfinite_elevation_result"
    else:
        reasons["elevation_gain_m"] = reasons["elevation_loss_m"] = "missing_final_elevation"
    duration_source = ("explicit_source_mapping" if "total_duration_s" in mapping
                       else "original_segment_point_timestamps")
    duration, error = (_mapped_duration(source, mapping) if "total_duration_s" in mapping
                       else _timestamp_duration(valid))
    if error:
        reasons["total_duration_s"] = error
    speed = distance / duration if duration is not None and duration > 0 else None
    if speed is None or not _finite(speed):
        speed = None
        reasons["average_speed_mps"] = (
            "duration_unavailable" if duration is None else
            "zero_duration" if duration == 0 else "nonfinite_speed_result"
        )
    metrics = {
        "total_distance_m": distance,
        "elevation_gain_m": gain,
        "elevation_loss_m": loss,
        "total_duration_s": duration,
        "average_speed_mps": speed,
    }
    mapped_paths = {}
    for metric, (keys, factor) in mapping.items():
        value = metrics[metric]
        converted = value / factor if value is not None else None
        if converted is not None and not _finite(converted):
            raise ValueError("mapped unit conversion is nonfinite: " + metric)
        parent = record
        for key in keys[:-1]:
            parent = parent.setdefault(key, {})
        parent[keys[-1]] = converted
        mapped_paths[metric] = ".".join(keys)
    metrics.update({
        "version": VERSION,
        "kind": kind,
        "completeness": {key: metrics[key] is not None for key in _UNITS},
        "unavailable_reasons": reasons,
        "sources": {
            "total_distance_m": "DistanceCalc.haversine_per_final_segment",
            "elevation_gain_m": "AscentCalc.filtered_threshold_per_final_segment",
            "elevation_loss_m": "AscentCalc.filtered_threshold_per_final_segment",
            "total_duration_s": duration_source,
            "average_speed_mps": "final_distance_divided_by_original_duration",
        },
        "calculation_policy": {
            "version": METRICS_VERSION,
            "distance_formula": "haversine",
            "earth_radius_m": EARTH_RADIUS,
            "vertical_algorithm": "AscentCalc.calculateVerticalDelta",
            "vertical_threshold_m": ASCENT_THRESHOLD_M,
            "vertical_filter_factor": FILTER_FACTOR,
            "reset_each_segment": True,
            "flush_unaccepted_tail": False,
            "sampling_sensitive": True,
        },
        "point_attributes": point_policies,
        "resampling_policy": "exact_ordered_identity_only; otherwise_unknown_attributes_null",
        "excluded_source_segment_indices": [i for i in range(len(segments))
                                            if len(segments[i].get("routePoints", [])) < 2],
        "field_sync": {
            "mapped_paths": mapped_paths,
            "unmapped_fields": "preserved_not_synchronized",
            "unknown_statistics_synchronized": False,
        },
    })
    record["route_metrics"] = metrics
    return record
