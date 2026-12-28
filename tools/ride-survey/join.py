"""Fill the stretches the bike computer missed with the planned route, and check them with the photos."""
from dataclasses import dataclass, replace

import numpy as np
from PIL import Image, ImageDraw

from ride import METERS_PER_MILE, OFF_ROUTE, Gap, Point, read_gpx

PICTURE, EDGE = 1500, 50
GROUND, PLANNED, RECORDED, FILLED, PHOTO = (28, 34, 32), (120, 130, 125), (255, 110, 40), (90, 190, 255), (255,) * 3


@dataclass
class Fill:
    gap: Gap
    meters: float | None  # nothing if an end of the gap is not on the planned route
    photos: list  # how many meters each photo taken in the gap was from the route


class Line:
    """The planned route, with the meters along it."""

    def __init__(self, places):
        self.places, self.steps = places, np.diff(places, axis=0)
        self.lengths = np.hypot(*self.steps.T)
        self.along = np.r_[0, np.cumsum(self.lengths)]

    def nearest(self, place):
        """How far a place is from the route, and how far along the route that is."""
        part = ((place - self.places[:-1]) * self.steps).sum(1) / np.maximum(self.lengths ** 2, 1e-9)
        part = np.clip(part, 0, 1)
        away = np.hypot(*(self.places[:-1] + part[:, None] * self.steps - place).T)
        at = int(away.argmin())
        return float(away[at]), float(self.along[at] + part[at] * self.lengths[at])


def fill(ride, path, photos):
    """The ride with its missing stretches filled in, and what was done to each one."""
    lats, lons = read_gpx(path)
    route = Line(ride.flat(lats, lons))
    miles, added, guesses, fills = ride.miles.copy(), [], [], []
    for gap in ride.gaps:
        if not gap.missing:
            continue
        before, after = gap.index, gap.index + 1
        (off, start), (off_after, end) = (route.nearest(ride.places[at]) for at in (before, after))
        inside = [(photo.start, *route.nearest(ride.flat(*photo.place)[0])) for photo in photos
                  if photo.start is not None and photo.place and gap.start < photo.start < gap.end]
        away = [meters for _, meters, _ in inside]
        if max(off, off_after) > OFF_ROUTE:
            fills.append(Fill(gap, None, away))
            continue
        between = np.flatnonzero((route.along > min(start, end)) & (route.along < max(start, end)))
        between = between if start <= end else between[::-1]
        corners = np.vstack([ride.places[before], route.places[between], ride.places[after]])
        ridden = np.r_[0, np.cumsum(np.hypot(*np.diff(corners, axis=0).T))]
        here = miles[before] + ridden / METERS_PER_MILE
        # The computer may have measured part of the gap itself; the filled line replaces that.
        miles[after:] += here[-1] - miles[after]
        added += [Point(float(lats[at]), float(lons[at]), float(mile), None) for at, mile in zip(between, here[1:-1])]
        # Photos on the route say when the ride was where. It never went backward between them.
        reached = 0.0
        pairs = [(gap.start, float(here[0]))]
        for time, meters, along in sorted(inside):
            if meters <= OFF_ROUTE:
                forward = (along - start) * (1 if start <= end else -1)
                reached = float(np.clip(forward, reached, ridden[-1]))
                pairs.append((time, float(here[0]) + reached / METERS_PER_MILE))
        guesses.append([*pairs, (gap.end, float(here[-1]))])
        fills.append(Fill(gap, float(ridden[-1]), away))
    return replace(ride, miles=miles, added=added, guesses=guesses), fills


def draw(ride, path, photos, out):
    """The planned route, the recorded ride, the filled stretches and the photos, to check by eye."""
    planned = ride.flat(*read_gpx(path))
    line = ride.flat([point.lat for point in ride.line], [point.lon for point in ride.line])
    low, size = line.min(0), np.ptp(line, axis=0)
    scale = PICTURE / max(size.max(), 1)
    width, height = (size * scale + 2 * EDGE).astype(int)

    def spots(places):
        return [(EDGE + x, height - EDGE - y) for x, y in (np.asarray(places) - low) * scale]

    image = Image.new("RGB", (int(width), int(height)), GROUND)
    pen = ImageDraw.Draw(image)
    pen.line(spots(planned), fill=PLANNED, width=3)
    filled = {gap.index for gap in ride.gaps if ride.guessed_at((gap.start + gap.end) / 2)}
    corners = spots(line)
    for first, last, a, b in zip(ride.line, ride.line[1:], corners, corners[1:]):
        missed = first.record is None or last.record is None or first.record in filled
        pen.line([a, b], fill=FILLED if missed else RECORDED, width=6)
    for x, y in [spots(ride.flat(*photo.place))[0] for photo in photos if photo.place]:
        pen.ellipse([x - 7, y - 7, x + 7, y + 7], fill=PHOTO)
    image.save(out)
