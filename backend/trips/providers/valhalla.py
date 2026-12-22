"""Truck routing (Valhalla, OpenStreetMap data)."""
from dataclasses import dataclass, field

from ..errors import TripError
from ..geo import decode_polyline, distance
from .http import fetch_json

URL = "https://valhalla1.openstreetmap.de/route"
MAX_LEG_MILES = 900  # the public server refuses truck legs above 1,500 km
EMPTY_TRUCK_LB = 35_000
LB_PER_TONNE = 2204.62
LAST_RESORT_PENALTY_S = 40_000  # below 43,200 the engine may use "no trucks" roads
# (metres around each point to look for a road, allow roads closed to trucks)
ATTEMPTS = ((60, False), (1_500, False), (1_500, True))


@dataclass
class Path:
    """A drivable path with the running distance and driving time at every point."""

    points: list
    miles: list
    seconds: list
    road_miles: dict = field(default_factory=dict)
    restricted: bool = False  # uses a road mapped as closed to trucks

    def __add__(self, other):
        roads = dict(self.road_miles)
        for name, miles in other.road_miles.items():
            roads[name] = roads.get(name, 0) + miles
        return Path(
            self.points + other.points,
            self.miles + [self.miles[-1] + m for m in other.miles],
            self.seconds + [self.seconds[-1] + s for s in other.seconds],
            roads,
            self.restricted or other.restricted,
        )


def _parse(trip, restricted):
    leg = trip["legs"][0]
    points = decode_polyline(leg["shape"])
    miles, seconds, roads = [0.0] * len(points), [0.0] * len(points), {}
    # Each maneuver has its own length and time, so speed varies along the path.
    for step in leg["maneuvers"]:
        first, last = step["begin_shape_index"], step["end_shape_index"]
        for name in step.get("street_names", []):
            roads[name] = roads.get(name, 0) + step["length"]
        pieces = [distance(points[i], points[i + 1]) for i in range(first, last)]
        total, run = sum(pieces), 0.0
        for i, piece in enumerate(pieces, start=first + 1):
            run += piece
            share = run / total if total else 1.0
            miles[i] = miles[first] + step["length"] * share
            seconds[i] = seconds[first] + step["time"] * share
    return Path(points, miles, seconds, roads, restricted)


def _request(body):
    return fetch_json("truck routing", "POST", URL, timeout=60, json=body, accept_status=(400,))


def route(start, end, load_lb, alternates=0, snap_end_to_highway=False):
    """Return one Path, plus up to `alternates` more when the engine finds them.

    A town's centre is often a square or a pedestrian street, so when no route starts
    there the engine may look further out for a road a truck can use. Roads mapped as
    closed to trucks are used only when there is no other way, and the path is then
    marked `restricted`.
    """
    gross_tonnes = round((EMPTY_TRUCK_LB + load_lb) / LB_PER_TONNE, 1)
    status, data = 400, {}
    for radius, restricted in ATTEMPTS:
        # The radius lets a point on a divided highway match either carriageway.
        locations = [{"lat": p[0], "lon": p[1], "radius": radius} for p in (start, end)]
        if snap_end_to_highway:
            locations[1].update(radius=25_000, search_filter={"min_road_class": "trunk"})
        truck = {"weight": gross_tonnes}
        if restricted:
            truck["hgv_no_access_penalty"] = LAST_RESORT_PENALTY_S
        body = {
            "locations": locations,
            "costing": "truck",
            "costing_options": {"truck": truck},
            "units": "miles",
        }
        if alternates:
            body["alternates"] = alternates
        status, data = _request(body)
        if status != 400:
            break
    if status == 400:
        raise TripError("No truck route was found between these places.")
    trips = [data["trip"], *(a["trip"] for a in data.get("alternates", []))]
    return [_parse(trip, restricted) for trip in trips]
