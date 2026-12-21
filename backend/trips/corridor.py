"""The grid of weather points around the routes that feeds the heatmap."""
from math import ceil, cos, floor, radians

from .geo import MILES_PER_DEGREE, interpolate

MAX_POINTS = 230
MIN_SPACING_MI = 10
BUFFER_MI = 30


def _grid(samples, spacing, reach):
    mid_lat = sum(lat for lat, _ in samples) / len(samples)
    lat_step = spacing / MILES_PER_DEGREE
    lon_step = spacing / (MILES_PER_DEGREE * cos(radians(mid_lat)))
    span = reach / spacing
    cells = set()
    for lat, lon in samples:
        row, col = lat / lat_step, lon / lon_step
        for r in range(ceil(row - span), floor(row + span) + 1):
            for c in range(ceil(col - span), floor(col + span) + 1):
                if (r - row) ** 2 + (c - col) ** 2 <= span**2:
                    cells.add((r, c))
    return [{"lat": round(r * lat_step, 3), "lon": round(c * lon_step, 3)} for r, c in sorted(cells)]


def build(paths):
    """An even grid near the routes, widened until it fits the weather request budget."""
    samples = []
    for path in paths:
        lats, lons = zip(*path.points)
        count = max(1, int(path.miles[-1] / 5))
        for i in range(count + 1):
            mile = path.miles[-1] * i / count
            samples.append(
                (interpolate(mile, path.miles, lats), interpolate(mile, path.miles, lons))
            )
    spacing = MIN_SPACING_MI
    while len(points := _grid(samples, spacing, max(BUFFER_MI, spacing))) > MAX_POINTS:
        spacing *= 1.15
    return {"points": points, "spacing_mi": round(spacing, 1)}
