"""Offline, bounded elevation sampling; no HTTP or invented missing heights."""
from collections import OrderedDict, defaultdict
import hashlib
from itertools import pairwise
import json
import math
import mmap
from pathlib import Path
import sqlite3
import struct
from xml.etree.ElementTree import iterparse

from .geometry import distance, point_segment
from .source_io import open_binary

SAMPLING_VERSION = "offline-height-sampling-1"


def key(point):
    return round(point[0] * 1e7), round(point[1] * 1e7)


class ObservedElevation:
    def __init__(self, observations, maximum_distance=20, maximum_segment=200):
        self.maximum_distance = maximum_distance
        self.exact = defaultdict(list)
        self.grid = defaultdict(list)
        self.segments = []
        if "parts" in observations:
            parts = observations["parts"]
            first = next((p for part in parts for p in part if p is not None), None)
            samples = (p for part in parts for p in part if p is not None)
            segments = ((a, b) for part in parts for a, b in pairwise(part) if a is not None and b is not None)
        else:
            samples = observations.get("samples", [])
            first = samples[0] if samples else None
            segments = observations.get("segments", [])
        self.origin = first[:2] if first is not None else [0, 0]
        self.cosine = max(0.01, math.cos(math.radians(self.origin[1])))
        for point in samples:
            self.exact[key(point)].append(point[2])
        for a, b in segments:
            span = distance(a, b)
            if not 0 < span <= maximum_segment:
                continue
            x0, y0 = self.project(a)
            x1, y1 = self.project(b)
            index = len(self.segments)
            self.segments.append((a, b))
            self.index_segment(index, x0, y0, x1, y1)

    def index_segment(self, index, x0, y0, x1, y1):
        for x in range(math.floor(min(x0, x1) / 50), math.floor(max(x0, x1) / 50) + 1):
            for y in range(math.floor(min(y0, y1) / 50), math.floor(max(y0, y1) / 50) + 1):
                self.grid[x, y].append(index)

    def project(self, point):
        return ((point[0] - self.origin[0]) * 111195 * self.cosine,
                (point[1] - self.origin[1]) * 111195)

    def lookup(self, point, radius=None):
        maximum = self.maximum_distance if radius is None else radius
        exact = self.exact.get(key(point))
        if exact:
            return (sum(exact) / len(exact), "matched") if max(exact) - min(exact) <= 10 else (None, "conflict")
        x, y = self.project(point)
        choices = []
        # Query neighbouring cells instead of copying every segment into all
        # radius-expanded cells. Wider matching does not multiply index storage.
        radius = maximum * max(1, self.cosine / max(.01, math.cos(math.radians(point[1])))) + 2
        candidates = set()
        for gx in range(math.floor((x-radius)/50), math.floor((x+radius)/50)+1):
            for gy in range(math.floor((y-radius)/50), math.floor((y+radius)/50)+1):
                candidates.update(self.grid.get((gx, gy), []))
        for index in candidates:
            a, b = self.segments[index]
            separation = point_segment(point, a, b)
            if separation > maximum:
                continue
            ax, ay = self.project(a)
            bx, by = self.project(b)
            norm = (bx - ax) ** 2 + (by - ay) ** 2
            t = max(0, min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / norm))
            choices.append((separation, a[2] + t * (b[2] - a[2])))
        if not choices:
            return None, "missing"
        choices.sort()
        near = [z for d, z in choices if d <= choices[0][0] + 2]
        # Repeated visits/crossings with conflicting heights remain unresolved.
        return (choices[0][1], "matched") if max(near) - min(near) <= 10 else (None, "conflict")

    def sample(self, point):
        return self.lookup(point)[0]


def interpolate_short_gaps(points, heights, protected, maximum_m=100,
                           maximum_slope=0.3, maximum_height_change=20):
    """Fill only bounded interior runs; never cross parts/conflicts or extrapolate."""
    cumulative = [0]
    for a, b in pairwise(points):
        cumulative.append(cumulative[-1] + distance(a, b))
    filled = []
    index = 0
    while index < len(heights):
        if heights[index] is not None:
            index += 1
            continue
        start = index
        while index < len(heights) and heights[index] is None:
            index += 1
        if start == 0 or index == len(heights) or any(protected[start:index]):
            continue
        span = cumulative[index] - cumulative[start - 1]
        change = heights[index] - heights[start - 1]
        if not 0 < span <= maximum_m or abs(change) > min(maximum_height_change, maximum_slope * span):
            continue
        for i in range(start, index):
            fraction = (cumulative[i] - cumulative[start - 1]) / span
            heights[i] = heights[start - 1] + fraction * change
            filled.append(i)
    return filled


class ElevationCache:
    def __init__(self, database, dem_dir=None, maximum_open=8):
        self.db = sqlite3.connect(database)
        self.db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS elevations(
          namespace TEXT,x INTEGER,y INTEGER,z REAL,PRIMARY KEY(namespace,x,y));
        CREATE TABLE IF NOT EXISTS imports(namespace TEXT PRIMARY KEY);
        """)
        self.directory = Path(dem_dir) if dem_dir else None
        self.maximum_open = maximum_open
        self.handles = OrderedDict()
        self.rasters = []
        self.environment = None
        if self.directory:
            files = sorted(p for p in self.directory.rglob("*") if p.suffix.lower() in (".hgt", ".tif", ".tiff"))
            main_tiles = {p for p in files if p.stem.upper().endswith(("_DEM", "_DSM"))}
            if main_tiles:
                files = [p for p in files if p.suffix.lower() == ".hgt" or p in main_tiles]
            else:
                files = [p for p in files if not p.stem.upper().endswith(("_MSK", "_EDM", "_FLM", "_HEM", "_WBM", "_QAI", "_STK"))]
            if not files:
                raise ValueError("DEM directory has no HGT/GeoTIFF files")
            signature = [[str(p.resolve()), p.stat().st_size, p.stat().st_mtime_ns] for p in files]
            self.namespace = "dem:" + hashlib.sha256(json.dumps([SAMPLING_VERSION, signature]).encode()).hexdigest()
            self.hgt = {p.stem.upper(): p for p in files if p.suffix.lower() == ".hgt"}
            tiffs = [p for p in files if p.suffix.lower() != ".hgt"]
            if tiffs:
                try:
                    import rasterio
                    from rasterio.warp import transform_bounds
                except ImportError:
                    raise ValueError("GeoTIFF DEM requires optional dependency rasterio") from None
                self.environment = rasterio.Env(GDAL_CACHEMAX=32 * 1024 * 1024)
                self.environment.__enter__()
                try:
                    for p in tiffs:
                        with rasterio.open(p) as raster:
                            if not raster.crs or raster.count != 1:
                                raise ValueError("DEM raster must have a CRS and one elevation band")
                            if raster.units[0] and raster.units[0].lower() not in ("m", "metre", "metres", "meter", "meters"):
                                raise ValueError("DEM heights must be metres; convert units first")
                            bounds = transform_bounds(raster.crs, "EPSG:4326", *raster.bounds)
                            self.rasters.append((p, bounds))
                except BaseException:
                    self.close()
                    raise
        else:
            self.namespace = "no-dem"
            self.hgt = {}

    def handle(self, path, hgt=False):
        if path not in self.handles:
            if len(self.handles) >= self.maximum_open:
                _, value = self.handles.popitem(last=False)
                value.close()
            if hgt:
                with path.open("rb") as stream:
                    value = mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
            else:
                import rasterio
                value = rasterio.open(path)
            self.handles[path] = value
        self.handles.move_to_end(path)
        return self.handles[path]

    def import_osm(self, path):
        path = Path(path)
        namespace = "osm:" + hashlib.sha256(json.dumps([str(path.resolve()), path.stat().st_size, path.stat().st_mtime_ns]).encode()).hexdigest()
        self.osm_namespace = namespace
        if self.db.execute("SELECT 1 FROM imports WHERE namespace=?", (namespace,)).fetchone():
            return
        with self.db, open_binary(path) as stream:
            context = iterparse(stream, events=("start", "end"))
            _, root = next(context)
            for event, element in context:
                if event != "end":
                    continue
                if element.tag == "node":
                    for tag in element.findall("tag"):
                        if tag.get("k") == "ele":
                            try:
                                z = float(tag.get("v"))
                                x, y = key([float(element.get("lon")), float(element.get("lat"))])
                            except (TypeError, ValueError):
                                continue
                            if math.isfinite(z):
                                self.db.execute("INSERT OR REPLACE INTO elevations VALUES(?,?,?,?)", (namespace, x, y, z))
                    root.clear()
                elif element.tag in ("way", "relation"):
                    root.clear()
            self.db.execute("INSERT INTO imports VALUES(?)", (namespace,))

    def sample(self, point):
        x, y = key(point)
        namespace = getattr(self, "osm_namespace", None)
        if namespace:
            row = self.db.execute("SELECT z FROM elevations WHERE namespace=? AND x=? AND y=?", (namespace, x, y)).fetchone()
            if row:
                return row[0], "osm"
        if not self.directory:
            return None, "missing"
        row = self.db.execute("SELECT z FROM elevations WHERE namespace=? AND x=? AND y=?", (self.namespace, x, y)).fetchone()
        if row is not None:
            return row[0], "dem" if row[0] is not None else "missing"
        lon, lat = point[:2]
        west, south = math.floor(lon), math.floor(lat)
        name = f"{'N' if south >= 0 else 'S'}{abs(south):02d}{'E' if west >= 0 else 'W'}{abs(west):03d}"
        z = None
        if name in self.hgt:
            tile = self.handle(self.hgt[name], hgt=True)
            size = math.isqrt(len(tile) // 2)
            if size < 2 or size * size * 2 != len(tile):
                raise ValueError("invalid HGT tile size")
            row = (south + 1 - lat) * (size - 1)
            column = (lon - west) * (size - 1)
            i, j = min(size - 2, math.floor(row)), min(size - 2, math.floor(column))
            values = [struct.unpack_from(">h", tile, 2 * ((i + dy) * size + j + dx))[0] for dy, dx in [(0, 0), (0, 1), (1, 0), (1, 1)]]
            if -32768 not in values:
                a, b = row - i, column - j
                z = (1-a)*((1-b)*values[0]+b*values[1])+a*((1-b)*values[2]+b*values[3])
        if z is None:
            for path, bounds in self.rasters:
                if bounds[0] <= lon <= bounds[2] and bounds[1] <= lat <= bounds[3]:
                    from rasterio.warp import transform
                    raster = self.handle(path)
                    rx, ry = transform("EPSG:4326", raster.crs, [lon], [lat])
                    value = next(raster.sample([(rx[0], ry[0])], masked=True))[0]
                    if not getattr(value, "mask", False) and math.isfinite(float(value)):
                        z = float(value) * raster.scales[0] + raster.offsets[0]
                        if not math.isfinite(z):
                            z = None
                            continue
                        break
        self.db.execute("INSERT OR REPLACE INTO elevations VALUES(?,?,?,?)", (self.namespace, x, y, z))
        return z, "dem" if z is not None else "missing"

    def close(self):
        for value in self.handles.values():
            value.close()
        if self.environment:
            self.environment.__exit__(None, None, None)
        self.db.commit()
        self.db.close()
