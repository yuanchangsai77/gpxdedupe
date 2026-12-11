"""Business-output metrics matching the supplied DistanceCalc/AscentCalc defaults.

Separate from geometry.py: routing, matching, and selection retain their kernels.
Coordinates are [longitude, latitude, optional height]; heights are metres.
"""
import math

EARTH_RADIUS = 6371009
ASCENT_THRESHOLD_M = 5.0
FILTER_FACTOR = 0.3
VERSION = "business-metrics-1"


def _finite(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def length(points):
    """Haversine spherical length in metres, no height or inter-part connector."""
    radians = []
    for point in points:
        if (not isinstance(point, (list, tuple)) or len(point) < 2
                or not all(_finite(v) for v in point[:2])
                or not -180 <= point[0] <= 180 or not -90 <= point[1] <= 90):
            raise ValueError("business distance requires finite WGS84 XY")
        radians.append((math.radians(point[1]), math.radians(point[0])))
    angular_length = 0.0
    for (lat1, lon1), (lat2, lon2) in zip(radians, radians[1:]):
        hav = (math.sin((lat1 - lat2) * 0.5) ** 2
               + math.sin((lon1 - lon2) * 0.5) ** 2 * math.cos(lat1) * math.cos(lat2))
        # A floating-point roundoff above 1 at antipodes is not invalid geometry.
        angular_length += 2 * math.asin(math.sqrt(max(0.0, min(1.0, hav))))
    return angular_length * EARTH_RADIUS


def vertical_delta(altitudes):
    """AscentCalc defaults, reset for each part; no unaccepted tail flush.

    Strict >5/<-5 thresholds, EMA 0.3, and two sequential if statements
    deliberately follow the supplied Java. Missing/nonfinite input is rejected;
    arithmetic overflow returns NaNs so the record builder marks it unavailable.
    """
    ascent = descent = 0.0
    is_ascent = is_descent = False
    accepted = filtered = None
    for altitude in altitudes:
        if not _finite(altitude):
            raise ValueError("business ascent requires complete finite metre heights")
        if accepted is None:
            accepted = filtered = altitude
            continue
        filtered = filtered * (1 - FILTER_FACTOR) + altitude * FILTER_FACTOR
        delta = filtered - accepted
        if not math.isfinite(filtered) or not math.isfinite(delta):
            return math.nan, math.nan
        if (is_ascent and delta > 0.0) or delta > ASCENT_THRESHOLD_M:
            ascent += delta
            is_ascent, is_descent = True, False
            accepted = filtered
        if (is_descent and delta < 0.0) or delta < -ASCENT_THRESHOLD_M:
            descent += -delta
            is_descent, is_ascent = True, False
            accepted = filtered
        if not math.isfinite(ascent) or not math.isfinite(descent):
            return math.nan, math.nan
    return ascent, descent
