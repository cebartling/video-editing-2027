"""The shaded ground of the flat maps.

A frame is a 16:9 area of the world. Places in it are in map units: 3840 across and 2160 down.
"""
import json

import numpy as np
from PIL import Image

from drawing import ease
from ground import MapError, background_urls, read_heights

UNITS = (3840, 2160)
METERS_PER_DEGREE = 111319.4908  # in Web Mercator, at any latitude
RADIUS = 6378137
CLOSEUP_DETAIL = 4  # pixels for each map unit; the whole frame has 2
SLOPE = 1.5  # how much slopes are exaggerated
MOUNTAINS = [[1750, [150, 122, 92]], [2050, [136, 120, 88]], [2250, [108, 108, 80]], [2400, [74, 92, 72]],
             [2750, [66, 92, 70]], [3100, [72, 98, 76]], [3450, [104, 116, 88]], [3650, [146, 138, 116]],
             [3900, [182, 172, 156]], [4050, [222, 218, 210]]]


class Frame:
    """Bounds are west, south, east and north in Web Mercator meters."""

    def __init__(self, bounds):
        self.bounds = tuple(bounds)

    @classmethod
    def around(cls, lats, lons):
        """Room on every side, and more above than below for the elevation strip and title."""
        x, y = mercator(lats, lons)
        width, height = np.ptp(x), np.ptp(y)
        height = np.ceil(max(height * 1.45, width * 1.25 * 9 / 16, 900) / 900) * 900
        width = height * 16 / 9
        west = round(((x.min() + x.max()) / 2 - width / 2) / 500) * 500
        south = round(((y.min() + y.max()) / 2 - height * .47) / 500) * 500
        return cls((west, south, west + float(width), south + float(height)))

    def units(self, lats, lons):
        x, y = mercator(lats, lons)
        west, south, east, north = self.bounds
        return np.column_stack([(x - west) / (east - west) * UNITS[0], (north - y) / (north - south) * UNITS[1]])

    def lat_lon(self, place):
        west, south, east, north = self.bounds
        x, y = west + place[0] / UNITS[0] * (east - west), north - place[1] / UNITS[1] * (north - south)
        return float(degrees_north(y)), float(x / METERS_PER_DEGREE)

    def miles_per_unit(self):
        west, south, east, north = self.bounds
        return (east - west) / UNITS[0] * np.cos(np.radians(degrees_north((south + north) / 2))) / 1609.34

    def part(self, area):
        """The bounds of an area given in map units: left, top, right and bottom."""
        west, _, east, north = self.bounds
        unit = (east - west) / UNITS[0]
        left, top, right, bottom = area
        return west + left * unit, north - bottom * unit, west + right * unit, north - top * unit


def mercator(lats, lons):
    return (np.asarray(lons, float) * METERS_PER_DEGREE,
            RADIUS * np.log(np.tan(np.pi / 4 + np.radians(np.asarray(lats, float)) / 2)))


def degrees_north(y):
    return np.degrees(2 * np.arctan(np.exp(y / RADIUS)) - np.pi / 2)


class Relief:
    def __init__(self, folder, closeup=None):
        try:
            saved = json.loads((folder / "frame.json").read_text())
        except OSError as error:
            raise MapError(f"no ground in {folder}; run fetch first") from error
        if closeup != saved["closeup"]:
            raise MapError("the closeup setting has changed; run fetch again")
        self.frame, self.closeup = Frame(saved["frame"]), closeup
        self.whole = Image.open(folder / "relief.png").convert("RGB")
        self.detail = Image.open(folder / "closeup.png").convert("RGB") if closeup else None
        self.grid = np.load(folder / "heights.npy", mmap_mode="r")

    def view(self, center, width, size):
        """A picture of the ground, and a function from map units to places in the picture."""
        height = width * 9 / 16
        x = min(max(center[0], width / 2), UNITS[0] - width / 2) - width / 2
        y = min(max(center[1], height / 2), UNITS[1] - height / 2) - height / 2

        def crop(image, left, top, detail):
            box = ((x - left) * detail, (y - top) * detail, (x - left + width) * detail, (y - top + height) * detail)
            return image.resize(size, Image.BICUBIC, box=box, reducing_gap=2)

        sharp = self._sharpness(x, y, width, height)
        picture = crop(self.whole, 0, 0, self.whole.width / UNITS[0]) if sharp < 1 else None
        if sharp > 0:
            left, top, right, _ = self.closeup
            detail = crop(self.detail, left, top, self.detail.width / (right - left))
            picture = Image.blend(picture, detail, sharp) if picture else detail
        scale = size[0] / width
        return picture.convert("RGBA"), lambda points: (np.asarray(points) - (x, y)) * scale

    def _sharpness(self, x, y, width, height):
        """How much of the close-up to use: all of it when zoomed in, none when it would not fill the view."""
        if not self.closeup:
            return 0
        left, top, right, bottom = self.closeup
        inside = x >= left and y >= top and x + width <= right and y + height <= bottom
        return ease((900 - width) / 300) if inside else 0

    def heights(self, points):
        """Meters."""
        detail = self.grid.shape[1] / UNITS[0]
        columns, rows = (np.clip((points[:, axis] * detail).astype(int), 0, self.grid.shape[1 - axis] - 1)
                         for axis in (0, 1))
        return np.array(self.grid[rows, columns])


def fetch(folder, frame, closeup=None, colors=None):
    """Download the heights and draw the relief."""
    folder.mkdir(exist_ok=True)
    (folder / "frame.json").unlink(missing_ok=True)  # until everything is here, there is no ground
    whole = download(frame.bounds, UNITS[0] * 2)
    np.save(folder / "heights.npy", whole)
    draw(whole, frame, (0, 0, *UNITS), colors).save(folder / "relief.png")
    if closeup:
        detail = download(frame.part(closeup), (closeup[2] - closeup[0]) * CLOSEUP_DETAIL)
        draw(detail, frame, closeup, colors).save(folder / "closeup.png")
    (folder / "frame.json").write_text(json.dumps({"frame": frame.bounds, "closeup": closeup}))


def download(bounds, columns):
    west, south, east, north = bounds
    degrees = (west / METERS_PER_DEGREE, degrees_north(south), east / METERS_PER_DEGREE, degrees_north(north))
    return read_heights(background_urls(degrees), bounds, (east - west) / columns, "EPSG:3857", "cubic")


def draw(heights, frame, area, colors):
    west, south, east, north = frame.bounds
    left, top, right, bottom = area
    cell = (east - west) / UNITS[0] * (right - left) / heights.shape[1]
    picture = paint(heights, cell * np.cos(np.radians(degrees_north((south + north) / 2))), colors or MOUNTAINS)
    # Darker toward the edges of the whole frame, so words and lines stand out.
    across = (left + np.arange(heights.shape[1]) * (right - left) / heights.shape[1]) / UNITS[0]
    down = (top + np.arange(heights.shape[0]) * (bottom - top) / heights.shape[0]) / UNITS[1]
    edge = np.hypot((across - .5) * 1.1, down[:, None] - .5)
    picture *= (1 - .28 * np.clip((edge - .42) / .3, 0, 1))[..., None]
    return Image.fromarray(np.clip(picture, 0, 255).astype("u1"))


def paint(heights, cell, colors):
    """Colors by height in meters, lit from three sides."""
    smooth = soften(heights)
    south, east = np.gradient(smooth, cell)
    south, east = south * SLOPE, east * SLOPE
    up = 1 / np.sqrt(east ** 2 + south ** 2 + 1)

    def lit(direction, angle):
        direction, angle = np.radians([direction, angle])
        return np.clip(-east * up * np.sin(direction) * np.cos(angle) + south * up * np.cos(direction) * np.cos(angle)
                       + up * np.sin(angle), 0, 1)

    light = .6 * lit(315, 42) + .25 * lit(270, 50) + .15 * lit(0, 55)
    levels = [level for level, _ in colors]
    picture = np.stack([np.interp(smooth, levels, shades) for shades in zip(*(color for _, color in colors))], -1)
    shadow = .55 * np.clip(.62 - light, 0, 1)[..., None]
    return picture * (.28 + 1.05 * light[..., None]) * (1 - shadow) + np.array([18, 28, 44.]) * shadow


def soften(heights, amount=1.6):
    reach = int(3 * amount)
    weights = np.exp(-.5 * (np.arange(-reach, reach + 1) / amount) ** 2)
    weights /= weights.sum()
    for axis in (0, 1):
        padded = np.pad(heights, [(reach, reach) if side == axis else (0, 0) for side in (0, 1)], mode="edge")
        heights = sum(weight * np.take(padded, np.arange(shift, shift + heights.shape[axis]), axis=axis)
                      for shift, weight in enumerate(weights))
    return heights
