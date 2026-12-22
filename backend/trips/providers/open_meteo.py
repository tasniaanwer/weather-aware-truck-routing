"""Hourly forecasts (Open-Meteo)."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import timedelta
from math import ceil

from django.core.cache import cache

from ..errors import ProviderError
from ..risk import Conditions
from .http import fetch_json

URL = "https://api.open-meteo.com/v1/forecast"
FIELDS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")
UNITS = {"wind_speed_unit": "mph", "precipitation_unit": "inch", "timeformat": "unixtime"}
BATCH = 100
HOUR = 3600
CACHE_SECONDS = 1800


@dataclass(frozen=True)
class Forecast:
    timezone: str
    start: int  # unix time of the first hour
    hourly: dict

    def _value(self, name, index):
        values = self.hourly[name]
        if not 0 <= index < len(values) or values[index] is None:
            raise ProviderError("The forecast does not cover the whole trip. Leave sooner.")
        return values[index]

    def at(self, timestamp):
        """Conditions at a moment.

        Wind is a reading on the hour, so it is interpolated. Rain and snow are
        totals for the hour before each stamp, so 14:20 uses the 15:00 total.
        """
        position = (timestamp - self.start) / HOUR
        before, after = int(position // 1), ceil(position)
        t = position - before

        def reading(name):
            return self._value(name, before) * (1 - t) + self._value(name, after) * t

        hour_end = before + 1
        rain = self._value("rain", hour_end) + self._value("showers", hour_end)
        # Rounded here, so a level is always judged on the same figures the driver sees.
        return Conditions(
            wind_mph=round(reading("wind_speed_10m"), 1),
            gust_mph=round(reading("wind_gusts_10m"), 1),
            rain_in_hr=round(rain, 2),
            snow_in_hr=round(self._value("snowfall", hour_end), 2),
        )


def _request(cells, **params):
    query = {
        "latitude": ",".join(f"{lat:.2f}" for lat, _ in cells),
        "longitude": ",".join(f"{lon:.2f}" for _, lon in cells),
        "timezone": "auto",
        **UNITS,
        **params,
    }
    # Usually two or three seconds; a rare slow answer is better asked again than waited out.
    _, body = fetch_json("weather", "GET", URL, timeout=20, retry_slow=True, params=query)
    return body if isinstance(body, list) else [body]


def forecasts(points, start, end):
    """One Forecast per point, covering start..end (aware UTC datetimes)."""
    # A day either side covers every local timezone, since dates are local to each point.
    first = (start - timedelta(days=1)).date().isoformat()
    last = (end + timedelta(days=1)).date().isoformat()
    # 0.05 degrees is about 3 miles: finer than the forecast models, and routes that
    # share a road share the lookup.
    cells = [(round(lat * 20) / 20, round(lon * 20) / 20) for lat, lon in points]
    keys = {c: f"wx:{c[0]:.2f}:{c[1]:.2f}:{first}:{last}" for c in cells}
    found = cache.get_many(keys.values())
    missing = [c for c, key in keys.items() if key not in found]
    batches = [missing[i : i + BATCH] for i in range(0, len(missing), BATCH)]

    def load(batch):
        return _request(batch, hourly=",".join(FIELDS), start_date=first, end_date=last)

    with ThreadPoolExecutor(max_workers=4) as pool:
        for batch, bodies in zip(batches, pool.map(load, batches)):
            for cell, body in zip(batch, bodies, strict=True):
                hourly = body["hourly"]
                found[keys[cell]] = Forecast(
                    body["timezone"], hourly["time"][0], {f: hourly[f] for f in FIELDS}
                )
    if missing:
        cache.set_many({keys[c]: found[keys[c]] for c in missing}, CACHE_SECONDS)
    return [found[keys[c]] for c in cells]


def timezone_at(point):
    key = f"tz:{point[0]:.2f}:{point[1]:.2f}"
    if (name := cache.get(key)) is None:
        name = _request([point], hourly="wind_speed_10m", forecast_hours=1)[0]["timezone"]
        cache.set(key, name, 7 * 24 * 3600)
    return name
