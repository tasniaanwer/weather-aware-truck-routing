"""Turn a trip request into scored, ranked routes."""
import re
from datetime import UTC, datetime, timedelta
from math import ceil
from zoneinfo import ZoneInfo

from . import corridor
from .errors import TripError
from .geo import distance, interpolate, simplify
from .providers import open_meteo
from .recommend import recommend
from .risk import Level, assess, severities
from .route_options import ROUTE_COUNT, find_routes

FORECAST_DAYS = 14  # the trip must end inside this
HEATMAP_HOURS = 48
INTERVALS = (10, 25, 50)  # miles between checkpoints
MAX_CHECKPOINTS = 360
ROAD_FACTOR = 1.3  # a long trip by road, against the straight line  # with the heatmap grid, stays under 600 forecasts a minute


def checkpoint_miles(total, interval):
    """Mile 0, every `interval` miles, and the destination.

    A regular checkpoint within a mile of the destination is dropped.
    """
    marks = [float(m) for m in range(0, ceil(total), interval) if m == 0 or total - m >= 1]
    return [*marks, total]


def covered_stretches(marks):
    """Each checkpoint speaks for the road halfway to its neighbours."""
    edges = [marks[0], *((a + b) / 2 for a, b in zip(marks, marks[1:])), marks[-1]]
    return list(zip(edges, edges[1:]))


# A road number written as one word: N1, M5, BR-116, NH48A.
ROAD_NUMBER = re.compile(r"[A-Z]{1,3}-?[0-9]+[A-Za-z]?")
# International numbers laid over national roads: E 15 runs on A 6, AH2 on N2.
OVERLAYS = {"E", "AH", "TAH"}
NUMBERED_SHARE = 0.3  # below this share of the trip, a route is named by its roads' names
NAMED_SHARE = 0.1  # the least share of the trip a named road needs to name the route


def _highway_number(road):
    """'I 80 West' -> 'I-80', 'US 30' -> 'US 30', 'N1' -> 'N1', '27' -> 'Road 27',
    'West 5th Avenue' -> None."""
    words = road.replace("Interstate", "I").split()
    if len(words) == 1 and ROAD_NUMBER.fullmatch(words[0]):
        return words[0]
    if len(words) == 1 and words[0].isdigit():
        return f"Road {words[0]}"
    for prefix, number in zip(words, words[1:]):
        if prefix.isalpha() and prefix.isupper() and len(prefix) <= 3 and number[0].isdigit():
            return f"I-{number}" if prefix == "I" else f"{prefix} {number}"
    return None


def _is_overlay(number):
    return number.split()[0].rstrip("-0123456789") in OVERLAYS


def _is_latin(name):
    """Latin letters, accents included, so the name reads the same as the rest of the page."""
    return all(ord(char) < 0x250 for char in name)


def _by_miles(roads):
    return sorted(roads, key=roads.get, reverse=True)


def _highways(path):
    """The roads worth naming a path by, most miles first.

    Road numbers where most of the way is numbered; otherwise the longest named roads,
    such as an expressway known only by its name.
    """
    total = path.miles[-1]
    numbered, named = {}, {}
    for name, miles in path.road_miles.items():
        if label := _highway_number(name):
            numbered[label] = max(numbered.get(label, 0), miles)
        elif miles >= NAMED_SHARE * total:
            named[name] = miles
    numbered = {n: m for n, m in numbered.items() if not _is_overlay(n)} or numbered
    if sum(numbered.values()) >= NUMBERED_SHARE * total:
        return _by_miles(numbered)
    # Map data often has a road's name both in the local script and in Latin letters.
    named = {n: m for n, m in named.items() if _is_latin(n)} or named
    return _by_miles(named) + _by_miles(numbered)


def route_names(paths):
    """Name each route by its two longest highways, or the next pair that is not taken."""
    names, taken = [], set()
    for number, path in enumerate(paths, start=1):
        highways = _highways(path)
        pairs = [highways[:2], *(highways[:1] + [other] for other in highways[2:])]
        # A set, because "I-94 and US 10" reads the same as "US 10 and I-94".
        free = next((p for p in pairs if p and frozenset(p) not in taken), None)
        taken.add(frozenset(free or ()))
        names.append("via " + " and ".join(free) if free else f"Local roads, option {number}")
    return names


def localize(naive, tz_name):
    try:
        return naive.replace(tzinfo=ZoneInfo(tz_name)).astimezone(UTC)
    except OverflowError:  # the first or last day a datetime can hold
        raise TripError("That departure date is not valid.") from None


def check_departure(departure, trip_seconds=0):
    now = datetime.now(UTC)
    if departure < now - timedelta(hours=1):
        raise TripError("That departure time has already passed at the origin.")
    length = timedelta(seconds=max(trip_seconds, HEATMAP_HOURS * 3600))
    if departure > now + timedelta(days=FORECAST_DAYS) - length:
        raise TripError("Forecasts do not reach that far. Pick a departure in the next 10 days.")


def _positions(path, marks):
    lats, lons = zip(*path.points)
    return [(interpolate(m, path.miles, lats), interpolate(m, path.miles, lons)) for m in marks]


def _score(route_id, name, path, marks, positions, forecasts, departure, load_lb):
    """Assess every checkpoint at its arrival time and total the miles per level."""
    start = departure.timestamp()
    checkpoints, miles_by_level = [], {level.name: 0.0 for level in Level}
    stretches = covered_stretches(marks)
    for mark, stretch, (lat, lon), forecast in zip(marks, stretches, positions, forecasts):
        eta = start + interpolate(mark, path.miles, path.seconds)
        conditions = forecast.at(eta)
        result = assess(conditions, load_lb)
        miles_by_level[result.level.name] += stretch[1] - stretch[0]
        checkpoints.append(
            {
                "mile": round(mark, 1),
                "from_mile": round(stretch[0], 2),
                "to_mile": round(stretch[1], 2),
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "eta": round(eta),
                "timezone": forecast.timezone,
                "wind_mph": conditions.wind_mph,
                "gust_mph": conditions.gust_mph,
                "rain_in_hr": conditions.rain_in_hr,
                "snow_in_hr": conditions.snow_in_hr,
                "level": result.level.name,
                "cause": result.cause,
                "load_adjusted": result.load_adjusted,
            }
        )
    total = path.miles[-1]
    weighted = sum(Level[name] * miles for name, miles in miles_by_level.items())
    kept = simplify(path.points)
    return {
        "id": route_id,
        "name": name,
        "truck_restricted": path.restricted,
        "distance_mi": round(total, 1),
        "duration_s": round(path.seconds[-1]),
        "miles_by_level": miles_by_level,
        "average_risk": weighted / total if total else 0.0,
        "worst_level": max(Level[c["level"]] for c in checkpoints).name,
        "checkpoints": checkpoints,
        "coordinates": [[round(path.points[i][1], 5), round(path.points[i][0], 5)] for i in kept],
        "coordinate_miles": [round(path.miles[i], 2) for i in kept],
    }


def _notice(count):
    if count == ROUTE_COUNT:
        return None
    noun = "route was" if count == 1 else "routes were"
    return f"Only {count} sensible truck {noun} found for this trip."


def _check_count(count, interval_mi, at_least=""):
    if count <= MAX_CHECKPOINTS:
        return
    advice = (
        "Choose a wider spacing."
        if interval_mi < max(INTERVALS)
        else "Plan it in two parts, with a stop in between."
    )
    raise TripError(
        f"This trip needs {at_least}{count} checkpoints at {interval_mi}-mile spacing, more than the "
        f"free weather service allows at once. {advice}"
    )


def _check_length(straight_miles, interval_mi):
    """Turn away a trip that is plainly too long before the slow search for its routes."""
    road_miles = ROAD_FACTOR * straight_miles
    _check_count(ROUTE_COUNT * ceil(road_miles / interval_mi), interval_mi, "about ")


def plan(origin, destination, departure_local, load_lb, interval_mi):
    _check_length(distance(origin, destination), interval_mi)
    tz_name = open_meteo.timezone_at(origin)
    departure = localize(departure_local, tz_name)
    check_departure(departure)  # before the slow routing calls
    paths = find_routes(origin, destination, load_lb)
    longest = max(p.seconds[-1] for p in paths)
    check_departure(departure, longest)

    marks = [checkpoint_miles(p.miles[-1], interval_mi) for p in paths]
    _check_count(sum(map(len, marks)), interval_mi)
    positions = [_positions(p, m) for p, m in zip(paths, marks)]
    weather = iter(
        open_meteo.forecasts(sum(positions, []), departure, departure + timedelta(seconds=longest))
    )
    routes = []
    named = zip(route_names(paths), paths, marks, positions)
    for i, (name, path, m, pos) in enumerate(named, start=1):
        route_weather = [next(weather) for _ in m]
        routes.append(
            _score(f"route-{i}", name, path, m, pos, route_weather, departure, load_lb)
        )

    ranking, recommendation = recommend(routes)
    for route in routes:  # round only after ranking on exact values
        route["average_risk"] = round(route["average_risk"], 2)
        route["miles_by_level"] = {k: round(v, 1) for k, v in route["miles_by_level"].items()}
    routes.sort(key=lambda r: ranking.index(r["id"]))
    return {
        "departure": round(departure.timestamp()),
        "origin_timezone": tz_name,
        "load_lb": load_lb,
        "interval_mi": interval_mi,
        "routes": routes,
        "recommendation": recommendation,
        "notice": _notice(len(routes)),
        "corridor": corridor.build(paths),
    }


def heatmap(points, departure, load_lb):
    """Severity for each grid point at every hour from departure to +48 h."""
    check_departure(departure)
    start = departure.timestamp()
    end = departure + timedelta(hours=HEATMAP_HOURS)
    layers = {"risk": [], "wind": [], "rain": [], "snow": []}
    for forecast in open_meteo.forecasts(points, departure, end):
        series = [
            severities(forecast.at(start + hour * 3600), load_lb)
            for hour in range(HEATMAP_HOURS + 1)
        ]
        for name, rows in layers.items():
            rows.append([round(s[name], 2) for s in series])
    return {"hours": HEATMAP_HOURS, "layers": layers}
