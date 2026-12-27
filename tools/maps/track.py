"""The track down the hillside, and where the riders were at each moment."""
import xml.etree.ElementTree as ElementTree
from datetime import datetime

import numpy as np

from ground import MapError

SPACING = 6  # meters; closer points are the GPS wandering during a stop
LIFT = 1.5  # meters the line is drawn above the ground
FEET = 3.28084
CLOCK_STEPS = 510
SPREAD = 24  # clock steps averaged on each side, about a twentieth of the descent


class Track:
    """Distances are meters along the track. `ground` gives the height at a place."""

    def __init__(self, x, y, times, ground, start, end):
        if not times[0] <= start < end <= times[-1]:
            raise MapError("the descent's times are outside the track")
        kept = [0]
        for index in range(1, len(x)):
            if np.hypot(x[index] - x[kept[-1]], y[index] - y[kept[-1]]) >= SPACING:
                kept.append(index)
        self.x, self.y = smooth(x[kept]), smooth(y[kept])
        self.z = ground(self.x, self.y) + LIFT
        self.distances = np.r_[0, np.cumsum(np.hypot(np.diff(self.x), np.diff(self.y)))]
        self.top, self.bottom = np.interp([start, end], times[kept], self.distances)
        self.clock = self._steady_clock(times[kept], start, end)

    def _steady_clock(self, times, start, end):
        """The GPS stalls and leaps, so average the place over time, but keep both ends exact."""
        places = np.interp(np.linspace(start, end, CLOCK_STEPS + 1), times, self.distances)
        total = np.r_[0, np.cumsum(places)]
        step = np.arange(CLOCK_STEPS + 1)
        reach = np.minimum(np.minimum(step, CLOCK_STEPS - step), SPREAD)
        return (total[step + reach + 1] - total[step - reach]) / (2 * reach + 1)

    def at(self, part):
        """The distance reached after this part of the descent's time, from 0 to 1."""
        return float(np.interp(part * CLOCK_STEPS, np.arange(CLOCK_STEPS + 1), self.clock))

    def place(self, distance):
        return np.array([np.interp(distance, self.distances, axis) for axis in (self.x, self.y, self.z)])

    def feet(self, distance):
        return float(self.place(distance)[2] - LIFT) * FEET

    def piece(self, first, last):
        """The x, y and z of the track between two distances."""
        inside = (self.distances > first) & (self.distances < last)
        return tuple(np.r_[start, axis[inside], end] for start, axis, end in
                     zip(self.place(first), (self.x, self.y, self.z), self.place(last)))


def smooth(values):
    return np.convolve(np.pad(values, 1, mode="edge"), [.25, .5, .25], "valid")


def read_gpx(path):
    """Times in seconds, latitudes and longitudes of the track points."""
    points = gpx_points(path)
    times = [child.text for point in points for child in point if name(child) == "time"]
    if len(times) != len(points):
        raise MapError(f"{path} has no times for some points")
    return np.array([datetime.fromisoformat(time).timestamp() for time in times]), *places(points)


def gpx_points(path):
    try:
        elements = list(ElementTree.parse(path).iter())
    except (OSError, ElementTree.ParseError) as error:
        raise MapError(f"cannot read {path}: {error}") from error
    points = [element for element in elements if name(element) == "trkpt"]
    if len(points) < 2:
        raise MapError(f"{path} has no track")
    return points


def places(points):
    """Latitudes and longitudes."""
    return tuple(np.array([float(point.get(key)) for point in points]) for key in ("lat", "lon"))


def name(element):
    return element.tag.rpartition("}")[2]
