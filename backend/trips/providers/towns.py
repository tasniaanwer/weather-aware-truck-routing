"""Towns by name or US ZIP code (Open-Meteo geocoding, GeoNames data). No street addresses."""
from .http import fetch_json

URL = "https://geocoding-api.open-meteo.com/v1/search"
COUNTRIES = {"US", "CA", "MX"}


def _towns(name, **params):
    params = {"name": name, "count": 20, "language": "en", **params}
    _, body = fetch_json("place search", "GET", URL, timeout=8, params=params)
    return [
        town
        for town in body.get("results", [])
        if town.get("country_code") in COUNTRIES and town.get("feature_code", "").startswith("PPL")
    ]


def _place(town, zip_code=None):
    region = " ".join(filter(None, (town.get("admin1"), zip_code)))
    country = None if town["country_code"] == "US" else town.get("country")
    label = ", ".join(filter(None, (town["name"], region, country)))
    return {"label": label, "lat": town["latitude"], "lon": town["longitude"]}


def by_name(query):
    places = {}
    for town in _towns(query):
        place = _place(town)
        places.setdefault(place["label"], place)
    return list(places.values())


def by_zip(code):
    return [_place(t, code) for t in _towns(code, countryCode="US") if code in t.get("postcodes", [])]
