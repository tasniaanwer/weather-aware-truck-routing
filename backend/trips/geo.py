"""Small geographic helpers. Points are (lat, lon); distances are miles."""
from bisect import bisect_left
from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_MI = 3958.8
MILES_PER_DEGREE = 69.0


def distance(a, b):
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MI * asin(sqrt(min(1.0, h)))


def interpolate(x, xs, ys):
    """Linear interpolation over ascending xs, clamped at both ends."""
    i = bisect_left(xs, x)
    if i == 0:
        return ys[0]
    if i == len(xs):
        return ys[-1]
    span = xs[i] - xs[i - 1]
    t = (x - xs[i - 1]) / span if span else 0.0
    return ys[i - 1] + (ys[i] - ys[i - 1]) * t


def offset_midpoint(a, b, fraction):
    """The midpoint of a-b, pushed sideways by `fraction` of the a-b distance."""
    scale = cos(radians((a[0] + b[0]) / 2))
    dx, dy = (b[1] - a[1]) * scale, b[0] - a[0]
    return (
        (a[0] + b[0]) / 2 + dx * fraction,
        (a[1] + b[1]) / 2 - dy * fraction / scale,
    )


def decode_polyline(encoded, precision=6):
    """Decode a Google-style encoded polyline (Valhalla uses precision 6)."""
    factor = 10**-precision
    points, values, shift, result = [], [0, 0], 0, 0
    axis = 0
    for char in encoded:
        byte = ord(char) - 63
        result |= (byte & 0x1F) << shift
        shift += 5
        if byte < 0x20:
            values[axis] += ~(result >> 1) if result & 1 else result >> 1
            if axis:
                points.append((values[0] * factor, values[1] * factor))
            axis ^= 1
            shift = result = 0
    return points


def simplify(points, tolerance_mi=0.04):
    """Douglas-Peucker. Returns the indices of the points to keep."""
    scale = cos(radians(points[len(points) // 2][0]))
    xy = [(lon * scale * MILES_PER_DEGREE, lat * MILES_PER_DEGREE) for lat, lon in points]
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    while stack:
        start, end = stack.pop()
        (x1, y1), (x2, y2) = xy[start], xy[end]
        dx, dy = x2 - x1, y2 - y1
        length_sq = dx * dx + dy * dy
        worst, worst_sq = None, tolerance_mi**2
        for i in range(start + 1, end):
            px, py = xy[i][0] - x1, xy[i][1] - y1
            t = max(0.0, min(1.0, (px * dx + py * dy) / length_sq)) if length_sq else 0.0
            d_sq = (px - t * dx) ** 2 + (py - t * dy) ** 2
            if d_sq > worst_sq:
                worst, worst_sq = i, d_sq
        if worst is not None:
            keep.add(worst)
            stack += [(start, worst), (worst, end)]
    return sorted(keep)
