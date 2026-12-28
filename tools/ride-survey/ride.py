"""The ride as the bike computer recorded it: places, miles, heights, pauses and missing stretches.

Times are seconds since 1970, in UTC.
"""
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import cached_property

import fitdecode
import numpy as np

METERS_PER_MILE = 1609.34
METERS_PER_DEGREE = 111320
PAUSE = 60  # seconds without a record
MOVED, CLIMBED = 200, 30  # meters; a pause that changed this much is missing data, not a stop
MOVING = 1  # meters a second
STOP, STOP_AREA = 240, 40  # seconds, and meters
OFF_ROUTE, SHORTEST_DETOUR = 150, .2  # meters, and miles


class SurveyError(Exception):
    """A problem with the settings or a file."""


@dataclass
class Gap:
    index: int  # the last record before it
    start: float
    end: float
    meters: float
    climbed: float
    missing: bool  # the ride went on without being recorded


@dataclass
class Stop:
    start: float
    end: float
    index: int


@dataclass
class Point:
    """A corner of the line that was ridden."""
    lat: float
    lon: float
    mile: float
    record: int | None  # nothing if it comes from a planned route


@dataclass
class Ride:
    times: np.ndarray
    lats: np.ndarray
    lons: np.ndarray
    miles: np.ndarray
    heights: np.ndarray  # meters
    speeds: np.ndarray  # meters a second
    added: list = field(default_factory=list)  # points from a planned route, where the ride was not recorded
    guesses: list = field(default_factory=list)  # for each filled gap, times and miles from its start to its end

    @cached_property
    def across(self):
        """Meters in a degree of longitude here."""
        return METERS_PER_DEGREE * np.cos(np.radians(self.lats.mean()))

    def flat(self, lats, lons):
        """Meters east and north."""
        return np.column_stack([np.asarray(lons) * self.across, np.asarray(lats) * METERS_PER_DEGREE])

    @cached_property
    def places(self):
        return self.flat(self.lats, self.lons)

    @cached_property
    def gaps(self):
        found = []
        for index in np.flatnonzero(np.diff(self.times) > PAUSE):
            meters = float(np.hypot(*(self.places[index + 1] - self.places[index])))
            climbed = float(self.heights[index + 1] - self.heights[index])
            found.append(Gap(int(index), float(self.times[index]), float(self.times[index + 1]), meters, climbed,
                             meters > MOVED or abs(climbed) > CLIMBED))
        return found

    def index_at(self, time):
        return min(int(np.searchsorted(self.times, time)), len(self.times) - 1)

    @cached_property
    def line(self):
        """Every point of the ride in order, with those from a planned route."""
        recorded = [Point(*values, number) for number, values in
                    enumerate(zip(self.lats.tolist(), self.lons.tolist(), self.miles.tolist()))]
        return sorted(recorded + self.added, key=lambda point: point.mile)

    @cached_property
    def known(self):
        """Times and miles, with the guesses."""
        return np.array(sorted([*zip(self.times, self.miles), *(pair for pairs in self.guesses for pair in pairs)])).T

    def mile_at(self, time):
        """Nothing outside the ride, or where it was not recorded and has not been filled in."""
        if not self.times[0] - PAUSE <= time <= self.times[-1] + PAUSE:
            return None
        if not self.guessed_at(time) and any(gap.missing and gap.start < time < gap.end for gap in self.gaps):
            return None
        return float(np.interp(time, *self.known))

    def guessed_at(self, time):
        return any(pairs[0][0] < time < pairs[-1][0] for pairs in self.guesses)

    def moving_at(self, times):
        index = np.minimum(np.searchsorted(self.times, times), len(self.times) - 1)
        return (np.abs(self.times[index] - times) < 2) & (self.speeds[index] > MOVING)

    def speed_over(self, first, last):
        """The mean in meters a second, where a pause counts as standing still."""
        times = np.arange(first, last)
        index = np.minimum(np.searchsorted(self.times, times), len(self.times) - 1)
        return float(np.where(np.abs(self.times[index] - times) < 2, self.speeds[index], 0).mean())

    def stops(self):
        """Times spent in one small area, whether or not the computer paused."""
        found, first = [], 0
        while first < len(self.times):
            away = np.hypot(*(self.places[first:] - self.places[first]).T) >= STOP_AREA
            last = first + int(np.argmax(away)) - 1 if away.any() else len(self.times) - 1
            if self.times[last] - self.times[first] > STOP:
                found.append(Stop(float(self.times[first]), float(self.times[last]), first))
                first = last
            first += 1
        return found

    def tenths(self):
        """The record at every tenth of a mile."""
        return np.unique(np.minimum(np.searchsorted(self.miles, np.arange(0, self.miles[-1], .1)),
                                    len(self.miles) - 1))

    def compare(self, path):
        """How much of the ride followed a planned route, from 0 to 1, and the miles between which it did not."""
        corners = self.flat(*read_gpx(path))
        line = np.vstack([np.linspace(a, b, max(2, int(np.hypot(*(b - a)) / 20))) for a, b in
                          zip(corners, corners[1:])])
        index = self.tenths()
        away = np.array([np.hypot(*(line - self.places[at]).T).min() > OFF_ROUTE for at in index])
        edges = np.flatnonzero(np.diff(np.r_[False, away, False]))
        miles = np.r_[self.miles[index], self.miles[-1]]
        detours = [(float(miles[a]), float(miles[b])) for a, b in edges.reshape(-1, 2)]
        return 1 - away.mean(), [(a, b) for a, b in detours if b - a > SHORTEST_DETOUR]

    def write_gpx(self, path):
        stamp = "%Y-%m-%dT%H:%M:%SZ"
        points = ""
        for point in self.line:
            details = "<src>planned route</src>"
            if point.record is not None:
                time = datetime.fromtimestamp(self.times[point.record], timezone.utc).strftime(stamp)
                details = f"<ele>{self.heights[point.record]:.1f}</ele><time>{time}</time>"
            points += f'<trkpt lat="{point.lat:.7f}" lon="{point.lon:.7f}">{details}</trkpt>\n'
        path.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="ride-survey" '
                        f'xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>\n{points}</trkseg></trk></gpx>\n')


def read_gpx(path):
    """The latitudes and longitudes of a track or a route."""
    try:
        points = [element for element in ElementTree.parse(path).iter()
                  if element.tag.rpartition("}")[2] in ("trkpt", "rtept")]
    except (OSError, ElementTree.ParseError) as error:
        raise SurveyError(f"cannot read {path}: {error}") from error
    if len(points) < 2:
        raise SurveyError(f"{path} has no track")
    return tuple(np.array([float(point.get(key)) for point in points]) for key in ("lat", "lon"))


def read_rides(paths):
    """All the ride files of a day as one ride, in order of time. The miles carry on from file to file."""
    files = sorted(((path, read_fit(path)) for path in paths), key=lambda file: file[1][0, 0])
    for (path, rows), (later, later_rows) in zip(files, files[1:]):
        if rows[-1, 0] >= later_rows[0, 0]:
            raise SurveyError(f"{path.name} and {later.name} overlap; list only one of them")
        later_rows[:, 3] += rows[-1, 3]
    times, lats, lons, meters, heights, speeds = np.vstack([rows for _, rows in files]).T
    return Ride(times, lats, lons, meters / METERS_PER_MILE, heights, speeds)


def read_fit(path):
    """Rows of time, latitude, longitude, meters ridden, height and speed. Holes are filled from both sides."""
    rows = []
    try:
        with fitdecode.FitReader(path) as reader:
            for frame in reader:
                if not isinstance(frame, fitdecode.FitDataMessage) or frame.name != "record":
                    continue
                value = {field.name: field.value for field in frame.fields if field.value is not None}
                rows.append([value["timestamp"].timestamp(),
                             *(value.get(key, np.nan) * 180 / 2 ** 31 for key in ("position_lat", "position_long")),
                             value.get("distance", np.nan),
                             value.get("enhanced_altitude", value.get("altitude", np.nan)),
                             value.get("enhanced_speed", value.get("speed", 0))])
    except (OSError, fitdecode.FitError) as error:
        raise SurveyError(f"cannot read {path}: {error}") from error
    rows = np.array(rows, float)
    if not len(rows) or np.isnan(rows[:, 1]).all():
        raise SurveyError(f"{path} has no places")
    for column in rows.T:
        known = ~np.isnan(column)
        column[:] = np.interp(rows[:, 0], rows[known, 0], column[known]) if known.any() else 0
    return rows
