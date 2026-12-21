"""The brief's risk table and load rules. This is the only place they live."""
from dataclasses import dataclass
from enum import IntEnum


class Level(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


# Lower bounds of Moderate, High, Severe and No Travel.
WIND_MPH = (25, 35, 45, 55)
RAIN_IN_HR = (0.10, 0.25, 0.50, 1.00)
SNOW_IN_HR = (0.5, 1.0, 2.0, 3.0)

SEVERE_WIND_LOAD_LB = 40_000  # heavier than this: High wind counts as Severe
NO_TRAVEL_WIND_LOAD_LB = 30_000  # heavier than this: Severe wind counts as No Travel


@dataclass(frozen=True)
class Conditions:
    wind_mph: float
    gust_mph: float
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True)
class Assessment:
    level: Level
    cause: str  # "wind", "rain" or "snow": the condition that set the level
    load_adjusted: bool  # True when a load rule raised the level


def wind_bounds(load_lb):
    """WIND_MPH with the load rules applied: a heavy load reaches a level at lower wind."""
    moderate, high, severe, no_travel = WIND_MPH
    if load_lb > NO_TRAVEL_WIND_LOAD_LB:
        no_travel = severe
    if load_lb > SEVERE_WIND_LOAD_LB:
        severe = high
    return moderate, high, severe, no_travel


def wind_level(mph, load_lb=0):
    return Level(sum(mph >= bound for bound in wind_bounds(load_lb)))


def precipitation_level(rate, bounds):
    """Shared edges (e.g. 0.25) take the higher level; No Travel is strictly above."""
    return Level(sum(rate >= b for b in bounds[:3]) + (rate > bounds[3]))


def assess(c: Conditions, load_lb) -> Assessment:
    """A checkpoint is as risky as its worst single condition."""
    wind = wind_level(c.wind_mph, load_lb)
    levels = {
        "wind": wind,
        "rain": precipitation_level(c.rain_in_hr, RAIN_IN_HR),
        "snow": precipitation_level(c.snow_in_hr, SNOW_IN_HR),
    }
    cause = max(levels, key=levels.get)
    return Assessment(
        level=levels[cause],
        cause=cause,
        load_adjusted=cause == "wind" and wind != wind_level(c.wind_mph),
    )


def _severity(value, bounds, level):
    """Continuous 0-5 version of a level, so the heatmap can shade between levels."""
    edges = (0, *bounds, bounds[-1] * 1.25)
    low, high = edges[level], edges[level + 1]
    return level + min(0.99, (value - low) / (high - low))


def severities(c: Conditions, load_lb):
    """Severity per heatmap layer. int(severity) always equals the matching level."""
    layers = {
        "wind": _severity(c.wind_mph, wind_bounds(load_lb), wind_level(c.wind_mph, load_lb)),
    }
    for name, rate, bounds in (
        ("rain", c.rain_in_hr, RAIN_IN_HR),
        ("snow", c.snow_in_hr, SNOW_IN_HR),
    ):
        layers[name] = _severity(rate, bounds, precipitation_level(rate, bounds))
    return {"risk": max(layers.values()), **layers}
