"""Towns by name or postcode (Open-Meteo geocoding, GeoNames data). No street addresses."""
from .http import fetch_json

URL = "https://geocoding-api.open-meteo.com/v1/search"


def _towns(name):
    params = {"name": name, "count": 20, "language": "en"}
    _, body = fetch_json("place search", "GET", URL, timeout=8, params=params)
    return [t for t in body.get("results", []) if t.get("feature_code", "").startswith("PPL")]


def _place(town, postcode=None):
    region = " ".join(filter(None, (town.get("admin1"), postcode)))
    label = ", ".join(dict.fromkeys(filter(None, (town["name"], region, town.get("country")))))
    return {"label": label, "lat": town["latitude"], "lon": town["longitude"]}


def by_name(query):
    places = {}
    for town in _towns(query):
        place = _place(town)
        places.setdefault(place["label"], place)
    return list(places.values())


def by_postcode(code):
    """Every town with this postcode: 1000 is Brussels, Sofia and Lausanne."""
    return [_place(t, code) for t in _towns(code) if code in t.get("postcodes", [])]
