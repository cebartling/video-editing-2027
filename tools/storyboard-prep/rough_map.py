"""Draw a simple animated map: a route that grows, and callouts that appear along it.

It shows the story and the timing, not the final look: no relief, no place names, no camera moves.
"""
import io
import math
import subprocess
import xml.etree.ElementTree as ElementTree
from bisect import bisect_left, bisect_right

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 960, 540
SMOOTH = 2  # lines are drawn this many times larger, then reduced
MARGIN = 50
MILES_PER_DEGREE = 69.0934
STEP = 0.005  # miles; closer points are GPS noise, which would make every stop add distance
SMALLEST_VIEW = 0.2  # miles
FADE = 0.35  # seconds

GROUND = (52, 64, 58)
ORANGE = (255, 98, 28)
WHITE = (255, 255, 255)
PAPER = (250, 250, 248)
INK = (24, 30, 34)
FONT = "/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf"
CARD = (330, 250)  # largest callout picture
CARD_CENTER = (WIDTH - 200, HEIGHT // 2)
ROUTE_WIDTH_WITH_CARDS = WIDTH - 400


class MapError(Exception):
    """A problem with a map's settings or files."""


def files(settings, folder):
    """Every file a map reads, checked to exist."""
    names = [*settings.get("route", []), *settings.get("earlier", [])]
    names += [callout["source"] for callout in settings.get("callouts", []) if "source" in callout]
    for name in names:
        if not (folder / name).is_file():
            raise MapError(f"{name} not found")
    return [folder / name for name in names]


class RoughMap:
    """A map lasting some seconds. Each frame depends only on its time."""

    def __init__(self, settings, folder, seconds):
        files(settings, folder)
        if not settings.get("route"):
            raise MapError("no route")
        route = [point for name in settings["route"] for point in read_gpx(folder / name)]
        earlier = [read_gpx(folder / name) for name in settings.get("earlier", [])]

        stretch = math.cos(math.radians(route[0][0]))
        route, *earlier = [
            [(lon * stretch * MILES_PER_DEGREE, -lat * MILES_PER_DEGREE) for lat, lon in line]
            for line in (route, *earlier)
        ]
        route = [route[index] for index in spaced(route, STEP)]
        distances = [0]
        for a, b in zip(route, route[1:]):
            distances.append(distances[-1] + math.dist(a, b))
        self.miles = distances[-1]

        self.dot = settings.get("dot") or [[0, 0], [seconds, self.miles]]
        times = [time for time, _ in self.dot]
        if times != sorted(set(times)):
            raise MapError("dot times must go up")
        self.callouts = [(callout, make_card(callout, folder)) for callout in settings.get("callouts", [])]

        self._fit(route, distances, earlier)
        # A pixel apart is as close as points need to be, and drawing fewer is much faster.
        placed = [self._place(point) for point in route]
        kept = spaced(placed, SMOOTH)
        self.points = [placed[index] for index in kept]
        self.distances = [distances[index] for index in kept]
        self.base = self._draw_base([[self._place(point) for point in line] for line in earlier])

    def mile_at(self, seconds):
        return interpolate(seconds, [time for time, _ in self.dot], [mile for _, mile in self.dot])

    def frame(self, seconds):
        mile = self.mile_at(seconds)
        image = self.base.copy()
        draw = ImageDraw.Draw(image)
        ridden = [*self.points[:bisect_right(self.distances, mile)], self._point_at(mile)]
        stroke(draw, ridden, WHITE, 8)
        stroke(draw, ridden, ORANGE, 5)
        for callout, _ in self.callouts:
            if seconds >= callout["from"]:
                disc(draw, self._point_at(callout["mile"]), 5, WHITE)
        disc(draw, ridden[-1], 9, WHITE)
        disc(draw, ridden[-1], 6, ORANGE)
        image = image.reduce(SMOOTH)

        ImageDraw.Draw(image).text((30, HEIGHT - 24), f"Mile {mile:.1f}", font=font(24), fill=WHITE, anchor="ls")
        for callout, card in self.callouts:
            shown = ease((seconds - callout["from"]) / FADE) * ease((callout["to"] - seconds) / FADE)
            if shown > 0:
                image = Image.blend(image, self._with_card(image, callout, card), shown)
        return image

    def _with_card(self, image, callout, card):
        image = image.copy()
        x, y = CARD_CENTER[0] - card.width // 2, CARD_CENTER[1] - card.height // 2
        marker = [value / SMOOTH for value in self._point_at(callout["mile"])]
        ImageDraw.Draw(image).line([*marker, x, CARD_CENTER[1]], fill=WHITE, width=2)
        image.paste(card, (x, y))
        return image

    def _fit(self, route, distances, earlier):
        """Show the part the dot rides, and all the earlier days."""
        ridden = [mile for _, mile in self.dot]
        first = bisect_left(distances, min(ridden))
        last = bisect_right(distances, max(ridden))
        shown = route[max(first - 1, 0):last + 1] + [point for line in earlier for point in line]
        xs, ys = zip(*shown)
        width = ROUTE_WIDTH_WITH_CARDS if self.callouts else WIDTH
        self.scale = min((width - 2 * MARGIN) / max(max(xs) - min(xs), SMALLEST_VIEW),
                         (HEIGHT - 2 * MARGIN) / max(max(ys) - min(ys), SMALLEST_VIEW))
        self.offset = (width / 2 - (min(xs) + max(xs)) / 2 * self.scale,
                       HEIGHT / 2 - (min(ys) + max(ys)) / 2 * self.scale)

    def _place(self, point):
        return tuple((value * self.scale + offset) * SMOOTH for value, offset in zip(point, self.offset))

    def _point_at(self, mile):
        return tuple(interpolate(mile, self.distances, axis) for axis in zip(*self.points))

    def _draw_base(self, earlier):
        image = Image.new("RGB", (WIDTH * SMOOTH, HEIGHT * SMOOTH), GROUND)
        draw = ImageDraw.Draw(image)
        for line in earlier:
            stroke(draw, line, (150, 157, 153), 4)
        stroke(draw, self.points, (118, 127, 122), 3)
        return image


def read_gpx(path):
    """Latitude and longitude of every track point, or of the route points if there is no track."""
    try:
        elements = list(ElementTree.parse(path).iter())
    except ElementTree.ParseError as error:
        raise MapError(f"{path.name} is not a GPX file: {error}") from error
    for wanted in ("trkpt", "rtept"):
        points = [(float(element.get("lat")), float(element.get("lon")))
                  for element in elements if element.tag.rpartition("}")[2] == wanted]
        if len(points) > 1:
            return points
    raise MapError(f"{path.name} has no track")


def spaced(line, gap):
    """Indexes of points at least this far apart. The first and last always stay."""
    kept = [0]
    for index in range(1, len(line) - 1):
        if math.dist(line[index], line[kept[-1]]) >= gap:
            kept.append(index)
    return [*kept, len(line) - 1]


def make_card(callout, folder):
    """A white card with the callout's picture, if it has one, over its title."""
    words = font(18)
    picture = read_picture(folder / callout["source"], callout.get("start", 0)) if "source" in callout else None
    if picture:
        picture.thumbnail(CARD)
    width = max(picture.width if picture else 0, int(words.getlength(callout["title"])) + 20)
    height = picture.height if picture else 0
    card = Image.new("RGB", (width + 12, height + 44), PAPER)
    if picture:
        card.paste(picture, ((card.width - picture.width) // 2, 6))
    ImageDraw.Draw(card).text((card.width / 2, height + 25), callout["title"], font=words, fill=INK, anchor="mm")
    return card


def read_picture(path, start):
    """A photo, or one frame of a video."""
    # ffmpeg finds nothing in a JPEG when asked to seek, even to 0.
    seek = ["-ss", str(start)] if start else []
    command = ["ffmpeg", "-v", "error", *seek, "-i", str(path), "-frames:v", "1",
               "-vf", "scale=660:500:force_original_aspect_ratio=decrease", "-c:v", "png", "-f", "image2pipe", "-"]
    result = subprocess.run(command, capture_output=True, stdin=subprocess.DEVNULL)
    if result.returncode or not result.stdout:
        raise MapError(f"{path.name} has no picture at {start} s: {result.stderr.decode().strip()}")
    return Image.open(io.BytesIO(result.stdout)).convert("RGB")


def interpolate(value, xs, ys):
    """The y at a value, holding the first and last y outside the range."""
    if value <= xs[0]:
        return ys[0]
    if value >= xs[-1]:
        return ys[-1]
    after = bisect_right(xs, value)
    part = (value - xs[after - 1]) / (xs[after] - xs[after - 1])
    return ys[after - 1] + part * (ys[after] - ys[after - 1])


def ease(value):
    value = min(max(value, 0), 1)
    return value * value * (3 - 2 * value)


def font(size):
    return ImageFont.truetype(FONT, size)


def stroke(draw, points, color, width):
    draw.line(points, fill=color, width=width * SMOOTH, joint="curve")
    for end in (points[0], points[-1]):
        disc(draw, end, width / 2, color)


def disc(draw, center, radius, color):
    draw.circle(center, radius * SMOOTH, fill=color)
