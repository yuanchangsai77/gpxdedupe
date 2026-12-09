"""Transfer existing elevations using verified part identity and route order."""
import math

from .elevation_cache import ObservedElevation
from .geometry import distance, point_segment

VERSION = "ordered-height-transfer-3"


def aligned_parts(source, observations):
    """Old compact caches are usable without rereading raw evidence."""
    parts = observations.get("parts")
    if parts is None or len(parts) != len(source):
        return None
    for original, observed in zip(source, parts):
        if len(original) != len(observed) or any(
            p is None or p[:2] != q[:2] or len(p) < 3
            or not isinstance(p[2], (int, float)) or isinstance(p[2], bool)
            or not math.isfinite(p[2]) for p, q in zip(observed, original)
        ):
            return None
    return parts


class OrderedElevation(ObservedElevation):
    """Bounded beam alignment, anchored at both ends of one original part.

    Spatial candidates remain within the configured distance. Sequence and
    progress penalties distinguish repeat visits without averaging their heights.
    Unresolved competing paths remain conflicts rather than invented elevations.
    """
    def __init__(self, points, maximum_distance):
        super().__init__({"parts": [points]}, maximum_distance, maximum_segment=math.inf)
        cumulative = [0.0]
        for a, b in zip(points, points[1:]):
            cumulative.append(cumulative[-1] + distance(a, b))
        positions = {id(p): s for p, s in zip(points, cumulative)}
        self.positions = [(positions[id(a)], positions[id(b)]) for a, b in self.segments]
        self.total = cumulative[-1]

    def index_segment(self, index, x0, y0, x1, y1):
        """Walk crossed cells, not the area of a sparse segment's rectangle."""
        x, y = math.floor(x0/50), math.floor(y0/50)
        end_x, end_y = math.floor(x1/50), math.floor(y1/50)
        dx, dy = x1-x0, y1-y0
        sx, sy = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
        tx = ((x+(dx > 0))*50-x0)/dx if dx else math.inf
        ty = ((y+(dy > 0))*50-y0)/dy if dy else math.inf
        step_x = 50/abs(dx) if dx else math.inf
        step_y = 50/abs(dy) if dy else math.inf
        while True:
            self.grid[x, y].append(index)
            if (x, y) == (end_x, end_y):
                break
            if y == end_y or (x != end_x and tx < ty):
                x += sx
                tx += step_x
            else:
                y += sy
                ty += step_y

    def candidates(self, point):
        x, y = self.project(point)
        radius = self.maximum_distance + 2
        indices = set()
        for gx in range(math.floor((x-radius)/50), math.floor((x+radius)/50)+1):
            for gy in range(math.floor((y-radius)/50), math.floor((y+radius)/50)+1):
                indices.update(self.grid.get((gx, gy), []))
        result = []
        for index in indices:
            a, b = self.segments[index]
            separation = point_segment(point, a, b)
            if separation > self.maximum_distance:
                continue
            ax, ay = self.project(a)
            bx, by = self.project(b)
            norm = (bx-ax)**2 + (by-ay)**2
            t = min(1.0, max(0.0, ((x-ax)*(bx-ax)+(y-ay)*(by-ay))/norm))
            start, end = self.positions[index]
            result.append((start+t*(end-start), a[2]+t*(b[2]-a[2]), separation))
        # Bound memory at dense repeated visits; retain diverse source positions.
        result.sort(key=lambda c: (c[2], c[0], c[1]))
        unique = []
        seen = set()
        for item in result:
            key = (round(item[0], 2), round(item[1], 2))
            if key not in seen:
                unique.append(item)
                seen.add(key)
        return unique[:64]

    def transfer(self, points):
        if not 2 <= len(points) <= 10000 or self.total <= 0:
            return None
        cumulative = [0.0]
        for a, b in zip(points, points[1:]):
            cumulative.append(cumulative[-1] + distance(a, b))
        layers, included, candidate_layers = [], [], []
        for i, point in enumerate(points):
            candidates = self.candidates(point)
            if not candidates:
                if i in (0, len(points)-1):
                    return None
                continue
            states = []
            if not layers:
                for s, z, separation in candidates:
                    if s <= 160:
                        states.append((s, z, (separation/20)**2+s/20, -1))
            else:
                step = cumulative[i] - cumulative[included[-1]]
                for s, z, separation in candidates:
                    best = None
                    for parent, (previous, _, cost, _) in enumerate(layers[-1]):
                        advance = s-previous
                        if advance < -10:
                            continue
                        score = cost+(separation/20)**2+abs(advance-step)/20+max(0, -advance)/5
                        if best is None or score < best[0]:
                            best = score, parent
                    if best is not None:
                        states.append((s, z, best[0], best[1]))
            if not states:
                return None
            states.sort(key=lambda state: (state[2], state[0], state[1]))
            layers.append(states[:16])
            retained = {(s[0], s[1]) for s in states[:16]}
            candidate_layers.append({(c[0], c[1]): (c[2]/20)**2 for c in candidates if (c[0], c[1]) in retained})
            included.append(i)
        if not layers or included[-1] != len(points)-1:
            return None
        final = [(state[2]+(self.total-state[0])/20, j) for j, state in enumerate(layers[-1]) if self.total-state[0] <= 160]
        if not final:
            return None
        final.sort()
        def trace(index):
            heights = []
            for layer in reversed(layers):
                _, z, _, index = layer[index]
                heights.append(z)
            return heights[::-1]
        heights = trace(final[0][1])
        # Backward costs expose ambiguity even when two histories merge into
        # the same later state; retaining only the best parent would hide it.
        ambiguous = set()
        tail = [self.total-state[0] for state in layers[-1]]
        tail = [value/20 if value <= 160 else math.inf for value in tail]
        for j in range(len(layers)-1, -1, -1):
            for state, remaining in zip(layers[j], tail):
                if state[2]+remaining <= final[0][0]+0.05 and abs(state[1]-heights[j]) > 10:
                    ambiguous.add(j)
            if j == 0:
                break
            step = cumulative[included[j]]-cumulative[included[j-1]]
            previous_tail = []
            for previous, _, _, _ in layers[j-1]:
                best = math.inf
                for (position, height, _, _), remaining in zip(layers[j], tail):
                    advance = position-previous
                    if advance >= -10:
                        # Recover the spatial cost from this point's candidate.
                        score = remaining+candidate_layers[j][position, height]+abs(advance-step)/20+max(0, -advance)/5
                        best = min(best, score)
                previous_tail.append(best)
            tail = previous_tail
        result = [(None, "missing") for _ in points]
        for j, i in enumerate(included):
            result[i] = (None, "conflict") if j in ambiguous else (heights[j], "ordered")
        return result


def smooth_profile(points, heights, maximum_slope=0.3):
    """A bounded, distance-based estimate, not a correction of observed heights.

    Median-filter nearby samples, then average the lower/upper Lipschitz
    envelopes. Both envelopes are maximum_slope-Lipschitz, as is their mean.
    Duplicate XY positions consequently receive the same height locally.
    """
    cumulative = [0.0]
    for a, b in zip(points, points[1:]):
        cumulative.append(cumulative[-1] + distance(a, b))
    filtered = []
    for i, height in enumerate(heights):
        nearby = sorted(heights[j] for j in range(max(0, i-8), min(len(heights), i+9))
                        if abs(cumulative[j]-cumulative[i]) <= 30)
        middle = len(nearby)//2
        filtered.append((nearby[middle] + nearby[(len(nearby)-1)//2])/2)
    lower, upper = filtered[:], filtered[:]
    for indices in (range(1, len(points)), range(len(points)-2, -1, -1)):
        direction = -1 if indices.step == 1 else 1
        for i in indices:
            j = i + direction
            allowance = maximum_slope * abs(cumulative[i]-cumulative[j])
            lower[i] = min(lower[i], lower[j]+allowance)
            upper[i] = max(upper[i], upper[j]-allowance)
    return [(a+b)/2 for a, b in zip(lower, upper)]


def smooth_transfer(source, points, maximum_distance=500, maximum_slope=0.3):
    """Explicit estimated fallback for one verified original/output part pair.

    Wider candidates, soft progress and height-continuity costs tolerate planner
    backtracking. No other routes/parts are sampled; absent local evidence is
    still missing, rather than extrapolated from arbitrarily distant terrain.
    """
    if not 2 <= len(points) <= 10000 or len(source) < 2:
        return None
    cumulative = [0.0]
    for a, b in zip(points, points[1:]):
        cumulative.append(cumulative[-1] + distance(a, b))
    if cumulative[-1] <= 0:
        return None
    for radius in sorted(set(min(r, maximum_distance) for r in (80, 150, 300, 500))):
        sampler = OrderedElevation(source, radius)
        if sampler.total <= 0:
            return None
        # A complete corresponding part must still start/end near its evidence.
        if distance(points[0], source[0]) > radius or distance(points[-1], source[-1]) > radius:
            continue
        layers = []
        failed = False
        for i, point in enumerate(points):
            if i == 0:
                candidates = [(0.0, source[0][2], distance(point, source[0]))]
            elif i == len(points)-1:
                candidates = [(sampler.total, source[-1][2], distance(point, source[-1]))]
            else:
                candidates = sampler.candidates(point)
            if not candidates:
                failed = True
                break
            states = []
            target = cumulative[i]/cumulative[-1]*sampler.total
            for position, height, separation in candidates:
                local = (separation/40)**2 + 0.02*abs(position-target)/80
                if not layers:
                    states.append((position, height, local, -1))
                    continue
                step = cumulative[i]-cumulative[i-1]
                expected = step*sampler.total/cumulative[-1]
                best = None
                for parent, (previous, previous_height, cost, _) in enumerate(layers[-1]):
                    advance = position-previous
                    # Continuity selects among crossing/repeated-visit candidates.
                    jump = max(0, abs(height-previous_height)-maximum_slope*step)
                    score = (cost+local+abs(advance-expected)/40
                             +max(0, -advance)/10+(jump/5)**2)
                    if best is None or score < best[0]:
                        best = score, parent
                states.append((position, height, best[0], best[1]))
            states.sort(key=lambda state: (state[2], state[0], state[1]))
            layers.append(states[:16])
        if failed:
            continue
        index = 0
        raw = []
        for layer in reversed(layers):
            _, height, _, index = layer[index]
            raw.append(height)
        raw.reverse()
        heights = smooth_profile(points, raw, maximum_slope)
        return heights, {
            "method": "same-part-spatial-order-smooth-estimate",
            "match_radius_m": radius,
            "maximum_slope": maximum_slope,
            "median_window_m": 30,
            "maximum_adjustment_m": max(abs(a-b) for a, b in zip(heights, raw)),
            "estimated_points": len(points),
        }
    return None
