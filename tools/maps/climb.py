"""How steep a ride is.

Grades come from the bike computer's air pressure when there is a FIT file, because the ground's heights are
wrong on bridges and in tunnels. Its heights drift during a day, but hardly within a tenth of a mile.
"""
import numpy as np

from ground import MapError
from route import METERS_PER_MILE

FEET = 3.28084
PRESSURE_WINDOW = .1  # miles that a grade is measured over
GROUND_WINDOW = .4  # longer, because heights beside the trail get mixed in


def grades(miles, heights, places, window):
    """The slope in percent of the best straight line through the heights around each place."""
    step = window / 40
    even = np.arange(miles[0], miles[-1] + step / 2, step)
    level = np.interp(even, miles, heights)
    # Sums from the start give the best line of any stretch at once.
    x, y = even * METERS_PER_MILE, level - level.mean()
    sums = [np.r_[0, np.cumsum(values)] for values in (np.ones_like(x), x, y, x * x, x * y)]
    first = np.searchsorted(even, np.asarray(places) - window / 2).clip(0, len(even) - 2)
    last = np.searchsorted(even, np.asarray(places) + window / 2, "right").clip(first + 2, len(even))
    count, x, y, xx, xy = (total[last] - total[first] for total in sums)
    return 100 * (count * xy - x * y) / (count * xx - x * x)


def read_climb(path):
    """Miles and heights in meters from a FIT file's air pressure, or None. Only changes while moving count."""
    if path.suffix.lower() != ".fit":
        return None
    import fitdecode

    rows = []
    try:
        with fitdecode.FitReader(path) as reader:
            for frame in reader:
                if isinstance(frame, fitdecode.FitDataMessage) and frame.name == "record":
                    meters = frame.get_value("distance", fallback=None)
                    height = frame.get_value("enhanced_altitude", fallback=None)
                    if height is None:
                        height = frame.get_value("altitude", fallback=None)
                    if meters is not None and height is not None:
                        rows.append((meters / METERS_PER_MILE, height))
    except (OSError, fitdecode.FitError) as error:
        raise MapError(f"cannot read {path}: {error}") from error
    if len(rows) < 2:
        return None
    miles, heights = np.array(rows).T
    moved = np.diff(miles) > 0
    return miles, heights[0] + np.r_[0, np.cumsum(np.diff(heights) * moved)]


def profile(path, miles, ground):
    """The heights of the ground in feet and the grades of the ride, at these miles."""
    pressure = read_climb(path)
    steep = grades(*pressure, miles, PRESSURE_WINDOW) if pressure else grades(miles, ground, miles, GROUND_WINDOW)
    return {"miles": miles.round(3).tolist(), "feet": (ground * FEET).round(1).tolist(), "grades": steep.round(2).tolist()}
