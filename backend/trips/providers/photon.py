"""Places and addresses by name (Photon, OpenStreetMap data)."""
import re

from .http import fetch_json

URL = "https://photon.komoot.io/api/"
COUNTRIES = {"US", "CA", "MX"}
TOO_BROAD = {"county", "state", "country"}  # areas, not places a truck can drive to


def _label(props):
    street = " ".join(filter(None, (props.get("housenumber"), props.get("street"))))
    parts = [props.get("name"), street, props.get("city"), props.get("state")]
    if props.get("countrycode") != "US":
        parts.append(props.get("country"))
    return ", ".join(dict.fromkeys(p for p in parts if p))


def _plain(name):
    """'St. Louis' and 'saint louis' compare equal."""
    return re.sub(r"\bst\b", "saint", name.lower().replace(".", "")).strip()


def search(query):
    # Bias to the middle of the US; ask for extra because some results are dropped.
    params = {"q": query, "limit": 20, "lang": "en", "lat": 39.8, "lon": -98.6, "zoom": 4}
    # Someone is typing, and there is a fallback, so do not wait long.
    _, body = fetch_json("place search", "GET", URL, timeout=4, params=params)
    wanted = _plain(query.split(",")[0])
    cities, others = {}, {}
    for feature in body.get("features", []):
        props = feature["properties"]
        label = _label(props)
        if props.get("countrycode") not in COUNTRIES or props.get("type") in TOO_BROAD or not label:
            continue
        # The city of that name comes before the airports and schools named after it.
        is_city = props.get("type") == "city" and _plain(props.get("name", "")) == wanted
        lon, lat = feature["geometry"]["coordinates"]
        place = {"label": label, "lat": lat, "lon": lon}
        (cities if is_city else others).setdefault(label, place)
    return list((cities | others).values())
