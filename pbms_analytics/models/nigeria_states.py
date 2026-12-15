"""
Which Nigerian state a point lies in, for the Analytics map. Ported from the NSR staff portal
(features/shared/geo/nigeria.ts: stateIndexAt and nearestStateIndex) so PBMS and the NSR put a household in the
same state.

Borders: static/src/data/nigeria_states.json, Natural Earth 1:10m (public domain), the same file the NSR uses, as a
list of {name, label [lat, lng], polygons}. Each polygon is its outer ring followed by any holes, as [lng, lat] pairs.
The page draws the map from the same file.
"""

import json
import os
from functools import lru_cache

STATES_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "src", "data", "nigeria_states.json")

# Around Nigeria (west, south, east, north), as in the NSR: anything outside is a typo or a test value.
NIGERIA_BBOX = (2.6, 4.0, 14.8, 14.0)

# A point this close (degrees) to a state's border corner, but outside every state, goes to that state. The 1:10m
# outlines are coarse on the coast, lagoons and creeks (Lagos especially).
NEAREST_MAX_DEGREES = 0.25


@lru_cache(maxsize=1)
def states():
    """[(name, polygons, bbox)] in file order."""
    with open(STATES_FILE, encoding="utf-8") as f:
        rows = json.load(f)
    result = []
    for row in rows:
        polygons = row["polygons"]
        xs = [x for polygon in polygons for x, _ in polygon[0]]
        ys = [y for polygon in polygons for _, y in polygon[0]]
        result.append((row["name"], polygons, (min(xs), min(ys), max(xs), max(ys))))
    return result


def _in_ring(lng, lat, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > lat) != (yj > lat) and lng < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _in_polygon(lng, lat, polygon):
    return _in_ring(lng, lat, polygon[0]) and not any(_in_ring(lng, lat, hole) for hole in polygon[1:])


def state_index_at(lat, lng):
    """Index of the state the point lies in, or -1."""
    for s, (_name, polygons, (w, south, e, n)) in enumerate(states()):
        if lng < w or lng > e or lat < south or lat > n:
            continue
        if any(_in_polygon(lng, lat, polygon) for polygon in polygons):
            return s
    return -1


@lru_cache(maxsize=200000)
def nearest_state_index(lat, lng):
    """Like state_index_at, but a point just off the borders goes to the state with the nearest border corner
    within NEAREST_MAX_DEGREES. -1 when nowhere near any state. Cached: callers pass points rounded to a grid."""
    inside = state_index_at(lat, lng)
    if inside >= 0:
        return inside
    best, best_d = -1, NEAREST_MAX_DEGREES * NEAREST_MAX_DEGREES
    for s, (_name, polygons, (w, south, e, n)) in enumerate(states()):
        # A corner within the limit needs the point within the limit of the bounding box.
        if (lng < w - NEAREST_MAX_DEGREES or lng > e + NEAREST_MAX_DEGREES
                or lat < south - NEAREST_MAX_DEGREES or lat > n + NEAREST_MAX_DEGREES):
            continue
        for polygon in polygons:
            for x, y in polygon[0]:
                d = (x - lng) * (x - lng) + (y - lat) * (y - lat)
                if d < best_d:
                    best, best_d = s, d
    return best


def state_name_at(lat, lng):
    """Name of the state for a point (nearest-state rule included), or None."""
    s = nearest_state_index(lat, lng)
    return states()[s][0] if s >= 0 else None
