"""Long-distance guide lines (OSRM). Only used to place stops for truck legs."""
from ..errors import TripError
from ..geo import decode_polyline
from .http import fetch_json

URL = "https://router.project-osrm.org/route/v1/driving/"


def guides(start, end, count):
    coords = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in (start, end))
    params = {"overview": "full", "geometries": "polyline6"}
    if count > 1:
        params["alternatives"] = count
    status, data = fetch_json(
        "route guide", "GET", URL + coords, timeout=60, params=params, accept_status=(400,)
    )
    if status == 400:
        raise TripError("No road route was found between these places.")
    return [decode_polyline(r["geometry"]) for r in data["routes"]]
