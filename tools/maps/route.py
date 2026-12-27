"""A ridden route, with the miles along it."""
import numpy as np

from ground import MapError
from track import gpx_points, places

METERS_PER_MILE = 1609.34
MILES_PER_DEGREE = 69.0934
GPX_STEP = 0.005  # miles; closer points are GPS noise, which would make every stop add distance


class Route:
    """`points` are in any flat units, and `miles` is the distance along the route at each of them."""

    def __init__(self, points, miles):
        self.points, self.miles = points, miles
        self.length = float(miles[-1])

    @classmethod
    def spaced(cls, points, miles, gap):
        """Without points closer than this along the route. The first and last always stay."""
        kept = [0]
        for index in range(1, len(miles) - 1):
            if miles[index] - miles[kept[-1]] >= gap:
                kept.append(index)
        kept.append(len(miles) - 1)
        return cls(points[kept], miles[kept])

    @classmethod
    def measured(cls, points):
        """With distances in the units of the points."""
        return cls(points, np.r_[0, np.cumsum(np.hypot(*np.diff(points, axis=0).T))])

    def at(self, mile):
        return np.array([np.interp(mile, self.miles, axis) for axis in self.points.T])

    def piece(self, first, last):
        inside = (self.miles > first) & (self.miles < last)
        return np.vstack([self.at(first), self.points[inside], self.at(last)])


def read_route(path):
    """Latitudes, longitudes and miles. A FIT file has the bike computer's own distance."""
    readers = {".fit": read_fit, ".gpx": read_measured_gpx}
    if path.suffix.lower() not in readers:
        raise MapError(f"{path} is not a GPX or FIT file")
    return readers[path.suffix.lower()](path)


def read_measured_gpx(path):
    lats, lons = places(gpx_points(path))
    flat = np.column_stack([lons * np.cos(np.radians(lats[0])), lats]) * MILES_PER_DEGREE
    miles, last = np.zeros(len(flat)), 0
    for index in range(1, len(flat)):
        step = np.hypot(*(flat[index] - flat[last]))
        moved = step >= GPX_STEP or index == len(flat) - 1
        miles[index] = miles[last] + (step if moved else 0)
        if moved:
            last = index
    return lats, lons, miles


def read_fit(path):
    import fitdecode

    rows, meters = [], 0
    try:
        with fitdecode.FitReader(path) as reader:
            for frame in reader:
                if not isinstance(frame, fitdecode.FitDataMessage) or frame.name != "record":
                    continue
                lat, lon, distance = (frame.get_value(key, fallback=None)
                                      for key in ("position_lat", "position_long", "distance"))
                meters = meters if distance is None else distance
                if lat is not None and lon is not None:
                    rows.append((lat * 180 / 2 ** 31, lon * 180 / 2 ** 31, meters / METERS_PER_MILE))
    except (OSError, fitdecode.FitError) as error:
        raise MapError(f"cannot read {path}: {error}") from error
    if len(rows) < 2:
        raise MapError(f"{path} has no track")
    return tuple(np.array(rows).T)
