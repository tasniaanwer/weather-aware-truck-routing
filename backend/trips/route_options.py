"""Find up to three genuinely different truck routes."""
import logging

from django.core.cache import caches

from .errors import ProviderError, TripError
from .geo import distance, interpolate, offset_midpoint
from .providers import osrm, valhalla

log = logging.getLogger(__name__)

ROUTE_COUNT = 3
MAX_OVERLAP = 0.85  # share of road two options may have in common
MAX_SLOWDOWN = 1.6  # times the fastest option
DETOURS = (0.15, -0.15, 0.28, -0.28, 0.08, -0.08)  # sideways, as a share of trip length
MAX_SNAP_MI = 30  # farthest a route may start or end from the place asked for
CELL = 0.02  # degrees; about 1.4 miles


def _point_at(path, mile):
    lats, lons = zip(*path.points)
    return interpolate(mile, path.miles, lats), interpolate(mile, path.miles, lons)


def _cells(path):
    """The grid cells a path passes through, sampled evenly by distance."""
    lats, lons = zip(*path.points)
    count = max(2, int(path.miles[-1]))
    marks = [path.miles[-1] * i / count for i in range(count + 1)]
    return {
        (
            round(interpolate(m, path.miles, lats) / CELL),
            round(interpolate(m, path.miles, lons) / CELL),
        )
        for m in marks
    }


def is_distinct(path, others):
    cells = _cells(path)
    for other in others:
        near = {
            (row + i, col + j)
            for row, col in _cells(other)
            for i in (-1, 0, 1)
            for j in (-1, 0, 1)
        }
        if len(cells & near) / len(cells) > MAX_OVERLAP:
            return False
    return True


def _doubles_back(first, second, reach=2.0):
    """True when the path leaves the joining point along the road it arrived on."""
    before = _point_at(first, first.miles[-1] - reach)
    after = _point_at(second, reach)
    return distance(before, after) < reach / 2


def _follow(guide, load_lb, **end_options):
    """Truck-route along a guide line in legs short enough for the routing server."""
    total = sum(distance(a, b) for a, b in zip(guide, guide[1:]))
    leg_length = total / -(-total // valhalla.MAX_LEG_MILES)
    stops, run = [guide[0]], 0.0
    for a, b in zip(guide, guide[1:]):
        run += distance(a, b)
        if run >= leg_length * len(stops) and total - run > 1:
            stops.append(b)
    stops.append(guide[-1])
    path = None
    for i, (a, b) in enumerate(zip(stops, stops[1:])):
        options = end_options if i == len(stops) - 2 else {}
        leg = valhalla.route(a, b, load_lb, **options)[0]
        path = path + leg if path else leg
    return path


def _routes(start, end, load_lb, count=1, **end_options):
    if distance(start, end) <= valhalla.MAX_LEG_MILES:
        return valhalla.route(start, end, load_lb, alternates=count - 1, **end_options)
    return [_follow(g, load_lb, **end_options) for g in osrm.guides(start, end, count)]


def _detour(start, end, load_lb, fraction):
    via = offset_midpoint(start, end, fraction)
    first = _routes(start, via, load_lb, snap_end_to_highway=True)[0]
    second = _routes(first.points[-1], end, load_lb)[0]
    return None if _doubles_back(first, second) else first + second


def _reaches(path, start, end):
    """Engines move a place to the nearest road, which can be an ocean away."""
    ends = ((start, path.points[0]), (end, path.points[-1]))
    return all(distance(wanted, got) <= MAX_SNAP_MI for wanted, got in ends)


def find_routes(start, end, load_lb):
    """Up to three Paths, fastest first."""
    key = f"routes:{start}:{end}:{load_lb}".replace(" ", "")
    if (chosen := caches["routes"].get(key)) is not None:
        return chosen

    chosen = []
    found = [p for p in _routes(start, end, load_lb, ROUTE_COUNT) if _reaches(p, start, end)]
    if not found:
        raise TripError("No road route was found between these places.")
    for path in sorted(found, key=lambda p: p.seconds[-1]):
        if is_distinct(path, chosen):
            chosen.append(path)
    chosen = chosen[:ROUTE_COUNT]

    # Engines do not promise alternates, so fill the gaps by way of a nearby highway.
    slowest_allowed = MAX_SLOWDOWN * chosen[0].seconds[-1]
    for fraction in DETOURS:
        if len(chosen) == ROUTE_COUNT:
            break
        try:
            path = _detour(start, end, load_lb, fraction)
        except ProviderError:
            break  # the service is struggling; show the routes already found
        except TripError as exc:
            log.info("Detour %s skipped: %s", fraction, exc)
            continue
        if path is None or path.seconds[-1] > slowest_allowed:
            continue
        if path.restricted and not chosen[0].restricted:
            continue  # never offer a closed road when an open one exists
        if is_distinct(path, chosen):
            chosen.append(path)

    chosen.sort(key=lambda p: p.seconds[-1])
    # A short list may be down to a passing provider problem, so keep it only briefly.
    caches["routes"].set(key, chosen, 3600 if len(chosen) == ROUTE_COUNT else 120)
    return chosen
