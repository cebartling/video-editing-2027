# /// script
# requires-python = ">=3.12"
# dependencies = ["fitdecode", "numpy", "pillow", "rasterio"]
# ///
"""Draw animated maps of a ride over shaded ground.

usage: flat_map.py fetch SETTINGS
       flat_map.py names SETTINGS NAMES.txt [--near MILES]
       flat_map.py still SETTINGS MAP 1,8,15 [--width N]
       flat_map.py video SETTINGS MAP OUT.mp4 [--width N]

SETTINGS is a JSON file kept with the ride. fetch downloads the ground into terrain/ beside it,
stills go into stills/, and frames of callout videos into callouts/.
"""
import argparse
import csv
import hashlib
import json
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

import drawing
import output
import relief
from drawing import GOLD, HEADING, INK, LABEL, ORANGE, WHITE, YELLOW, clamp, ease
from ground import MapError
from output import FRAMES_PER_SECOND
from relief import Frame, Relief
from route import Route, read_route

SIZE = (1920, 1080)  # word positions and line widths are for this size
ROUTE_STEP = .008  # miles between the points of today's route
STRIP_STEP = .025  # miles between heights in the elevation strip
FEET = 3.28084
CREDIT = "Elevation and place names: U.S. Geological Survey"
PALE = (214, 232, 240)
GRAY = (220, 226, 230)
CARD_PAPER = (250, 250, 248, 255)
CARD_INK = (24, 30, 34, 255)
PHOTOS = {".jpg", ".jpeg", ".png"}


class Ride:
    """The routes, the ground and the names that every map of a ride shares."""

    def __init__(self, settings_path, width=None):
        self.path = Path(settings_path)
        self.settings = read_settings(self.path)
        self.size = (width or SIZE[0], (width or SIZE[0]) * 9 // 16)
        self.scale = self.size[0] / SIZE[0]
        self.relief = Relief(self.path.parent / "terrain", self.settings.get("closeup"))
        frame = self.relief.frame

        lines = [read_route(self.path.parent / name) for name in self.settings["days"]]
        days = [frame.units(lats, lons) for lats, lons, _ in lines]
        self.today = Route.spaced(days[-1], lines[-1][2], ROUTE_STEP)
        self.earlier = Route.measured(np.vstack(days[:-1])) if days[1:] else None
        self.days = [Route.measured(day[::max(1, len(day) // 1500)]) for day in days]
        self.names = {key: name | {"place": frame.units(*([value] for value in name["at"]))[0]}
                      for key, name in self.settings.get("names", {}).items()}

        self.strip_miles = np.arange(0, self.today.length, STRIP_STEP)
        heights = self.relief.heights(np.array([self.today.at(mile) for mile in self.strip_miles]))
        self.strip = np.convolve(np.pad(heights, 7, mode="edge"), np.ones(15) / 15, "valid")

    def map(self, name):
        try:
            settings = self.settings["maps"][name]
        except KeyError:
            raise MapError(f"no map called {name}; there are {', '.join(self.settings['maps'])}") from None
        kinds = {"overview": Overview, "follow": Follow, "trip": Trip}
        if settings.get("type") not in kinds:
            raise MapError(f"{name}: unknown type {settings.get('type')}")
        try:
            return kinds[settings["type"]](self, settings)
        except KeyError as error:
            raise MapError(f"{name} has no {error} setting") from error

    def name(self, key):
        if key not in self.names:
            raise MapError(f"{key} is not in names")
        return self.names[key]

    def file(self, name):
        path = self.path.parent / name
        if not path.is_file():
            raise MapError(f"{path} not found")
        return path


def read_settings(path):
    try:
        settings = json.loads(path.read_text())
    except OSError as error:
        raise MapError(f"cannot read {path}: {error.strerror}") from error
    except json.JSONDecodeError as error:
        raise MapError(f"{path} is not JSON: {error}") from error
    for key in ("days", "maps"):
        if not settings.get(key):
            raise MapError(f"{path} has no {key!r} setting")
    return settings


class Map:
    """Each frame depends only on its time."""

    def __init__(self, ride, settings):
        self.ride, self.settings = ride, settings
        self.size, self.scale = ride.size, ride.scale
        self.seconds = settings["seconds"]

    def layer(self):
        return drawing.layer(self.size)

    def stroke(self, layer, points, color, width):
        drawing.stroke(layer, points, color, width, self.scale)

    def dot(self, layer, point, radius, color, ring=INK, shown=1):
        drawing.dot(layer, point, radius, color, self.scale, ring, shown)

    def route(self, layer, points, edge, width):
        self.stroke(layer, points, WHITE, edge)
        self.stroke(layer, points, ORANGE, width)

    def faded(self, image, shown, draw):
        """Draw at full strength on a layer, then fade the layer, so lines that cross do not get darker."""
        if shown <= 0:
            return
        layer = self.layer()
        draw(layer)
        layer = layer.reduce(2)
        if shown < 1:
            layer.putalpha(layer.getchannel("A").point(lambda value: int(value * shown)))
        image.alpha_composite(layer)

    def moving_view(self, seconds):
        """The view between the map's first and last."""
        view = self.settings["view"]
        part = ease((seconds - view["start"]) / view["length"])
        x, y, width = (first + (last - first) * part for first, last in zip(view["from"], view["to"]))
        return self.ride.relief.view((x, y), width, self.size)

    def tags(self, layer, place, names, cover=0, panel=0, heading=0):
        """Mark named places, and return their words. They give way to callouts, the strip and the heading."""
        words, draw = [], ImageDraw.Draw(layer)
        for name, shown in names:
            point = place(name["place"])
            x, y = point / self.scale
            side, peak = name.get("side", "right"), name["kind"] == "peak"
            shown *= clamp((x - 40) / 60) * clamp((1880 - x) / 60) * clamp((y - 60) / 25) * clamp((1040 - y) / 40)
            if side == "right" and x > 1700 or side == "left" and x < 210:
                shown = 0
            if y > 780:
                shown *= 1 - panel * clamp((y - 780) / 50)
            if x + (230 if side == "right" else 0) > 1110 and 120 < y < 760:
                shown *= 1 - cover
            if x < 1000 and y < 150:
                shown *= 1 - heading
            if shown <= .01:
                continue
            if peak:
                for size, color in ((13, (18, 24, 28)), (9, WHITE)):
                    size, (left, top) = size * 2 * self.scale, point * 2
                    draw.polygon([(left, top - size), (left + size, top + size * .72), (left - size, top + size * .72)],
                                 fill=(*color, int(255 * shown)))
            else:
                self.dot(layer, point, 5, PALE, shown=shown)
            size, color = (23, WHITE) if peak else (21, PALE)
            spot = {"right": (x + 19, y, size, "lm"), "left": (x - 19, y, size, "rm"), "below": (x + 8, y + 13, 21, "rt")}
            words.append((name["text"], LABEL, spot[side], color, shown))
        return words

    def signs(self, place, seconds):
        """Words tied to a part of a day, such as huts and day numbers."""
        words = []
        for sign in self.settings.get("places", []):
            day = self.ride.days[sign["day"] - 1]
            x, y = place(day.at(sign["part"] * day.length)) / self.scale
            inside = clamp((x - 60) / 60) * clamp((1860 - x) / 60) * clamp((1050 - y) / 40)
            shown = ease((seconds - sign["in"]) / .5) * sign.get("strength", 1) * inside
            across, down = sign.get("offset", (24, 0))
            last = sign["day"] == len(self.ride.days) and sign["part"] == 1
            words.append((sign["text"], LABEL, (x + across, y + down, sign.get("size", 26), sign.get("anchor", "lm")),
                          YELLOW if last else WHITE, shown))
        return words


class Overview(Map):
    """The earlier days draw and fade, then today's route draws, with a title at the start."""

    def __init__(self, ride, settings):
        super().__init__(ride, settings)
        self.names = [(ride.name(key), time) for key, time in settings.get("names", {}).items()]
        self.title = [settings[key] for key in ("title", "subtitle", "date", "facts")]
        self.title_out, self.today = settings["title_out"], settings["today"]
        self.earlier = settings["earlier"] if ride.earlier else None
        end = self.today["start"] + self.today["length"]
        before = self.earlier or {"start": self.today["start"], "length": 0}
        self.dots = settings.get("dots") or [before["start"] - .4, before["start"] + before["length"] - .2, end - .1]

    def frame(self, seconds):
        ride, scale = self.ride, self.scale
        image, place = self.moving_view(seconds)
        title = 1 - ease((seconds - self.title_out) / .8)
        lines = [ease((seconds - start) / length) * title for start, length in ((.5, .8), (1, .8), (1.6, .7))]
        self._shade(image, title)

        layer = self.layer()
        words = self.tags(layer, place, [(name, ease((seconds - time) / .6)) for name, time in self.names])
        first, here, there = (ease((seconds - time) / length) for time, length in zip(self.dots, (.6, .5, .5)))
        if self.earlier:
            self._draw_earlier(image, layer, place, seconds, first)
        part = (seconds - self.today["start"]) / self.today["length"]
        reached = ride.today.length * steady(part)
        if reached > .02:
            self.route(layer, place(ride.today.piece(0, reached)), 8, 5.4)
        if here:
            self.dot(layer, place(ride.today.at(0)), 11, WHITE, shown=here)
        if 0 < part < 1:
            self.dot(layer, place(ride.today.at(reached)), 9, ORANGE)
        if there:
            self.dot(layer, place(ride.today.at(ride.today.length)), 11 + 8 * (1 - there), GOLD, shown=there)
        if lines[0]:
            length = 665 * ease((seconds - .5) / .8)
            ImageDraw.Draw(layer).line([(180 * scale, 1782 * scale), ((90 + length) * 2 * scale, 1782 * scale)],
                                       fill=(*ORANGE, int(255 * title)), width=int(8 * scale))
        image.alpha_composite(layer.reduce(2))

        name, subtitle, date, facts = self.title
        words += [(name, HEADING, (90, 660, 100, "la"), WHITE, lines[0]),
                  (subtitle, LABEL, (90, 770, 42, "la"), WHITE, lines[1]),
                  (date, LABEL, (90, 830, 33, "la"), GRAY, lines[1]),
                  (facts, LABEL, (90, 911, 33, "la"), WHITE, lines[2]),
                  (CREDIT, LABEL, (1895, 1060, 15, "rd"), (225, 225, 225), .75 * lines[1])]
        drawing.write(image, words + self.signs(place, seconds), scale)
        image = image.convert("RGB")
        if self.settings.get("from_black") and seconds < .6:
            image = Image.blend(Image.new("RGB", image.size), image, ease(seconds / .6))
        return image

    def signs(self, place, seconds):
        """The place where the trip began dims with the earlier days."""
        words = super().signs(place, seconds)
        if self.earlier:
            dimmed = 1 - .35 * self._fade(seconds)
            for index, sign in enumerate(self.settings.get("places", [])):
                if sign["day"] == 1 and sign["part"] == 0:
                    words[index] = (*words[index][:-1], words[index][-1] * dimmed)
        return words

    def _fade(self, seconds):
        return ease((seconds - self.earlier["fade"]) / 1.4)

    def _draw_earlier(self, image, layer, place, seconds, first):
        earlier = self.ride.earlier
        part = (seconds - self.earlier["start"]) / self.earlier["length"]
        reached = earlier.length * steady(part)
        fade = self._fade(seconds)
        if reached > 5:
            points = place(earlier.piece(0, reached))
            self.faded(image, .5 * fade, lambda sheet: self.stroke(sheet, points, WHITE, 4.2))
            self.faded(image, 1 - fade, lambda sheet: self.route(sheet, points, 7, 4.6))
        if first:
            self.dot(layer, place(earlier.at(0)), 9, WHITE, shown=first * (1 - .35 * fade))
        if 0 < part < 1:
            self.dot(layer, place(earlier.at(reached)), 9, ORANGE)

    def _shade(self, image, shown):
        """Darken the lower left, behind the title."""
        if shown <= 0:
            return
        across, down = np.arange(96) / 96, np.arange(54)[:, None] / 54
        dark = 150 * shown * np.clip((.56 - across) / .16, 0, 1) * np.clip((down - .42) / .16, 0, 1)
        mask = Image.fromarray(dark.astype("u1")).resize(image.size, Image.BICUBIC)
        image.paste(Image.new("RGBA", image.size, (8, 14, 16, 255)), (0, 0), mask)


class Follow(Map):
    """Close to today's route, following the dot, with callouts and an elevation strip."""

    def __init__(self, ride, settings):
        super().__init__(ride, settings)
        self.times, self.miles = zip(*settings["dot"])
        if list(self.times) != sorted(set(self.times)):
            raise MapError("dot times must go up")
        self.first, self.width, self.heading = settings["start"], settings["width"], settings["heading"]
        self.names = [ride.name(key) for key in settings.get("names", ride.names)]
        self.callouts = [Callout(ride, callout) for callout in settings.get("callouts", [])]
        low, high = ride.strip.min(), ride.strip.max()
        room = max(high - low, 50) * .15
        self.low, self.high = ride.settings.get("heights", (low - room, high + room))

    def mile(self, seconds):
        """Averaged over a second, so the dot eases between speeds."""
        return float(np.mean(np.interp(seconds + np.arange(-.5, .51, .05), self.times, self.miles)))

    def camera(self, seconds):
        x, y, width = self.first
        closer = ease(seconds / 2.4)
        around = np.mean([self.ride.today.at(self.mile(seconds + shift)) for shift in np.arange(-.9, .91, .15)], axis=0)
        width = np.exp(np.log(width) * (1 - closer) + np.log(self.width) * closer)
        # Leave room on the right for callouts, and below for the strip.
        target = around + np.array([.2 if self.callouts else 0, .05]) * width
        return np.array([x, y]) * (1 - closer) + target * closer, width

    def frame(self, seconds):
        ride, today, scale = self.ride, self.ride.today, self.scale
        image, place = ride.relief.view(*self.camera(seconds), self.size)
        mile = self.mile(seconds)
        shown = ease((seconds - .8) / .8)
        cover = max([callout.shown(seconds) for callout in self.callouts], default=0)

        layer = self.layer()
        words = self.tags(layer, place, [(name, 1) for name in self.names], cover, shown, 1)
        if ride.earlier:
            before = place(ride.earlier.points)
            self.faded(image, .45, lambda sheet: self.stroke(sheet, before, WHITE, 4))
        if mile < today.length - .01:
            rest = place(today.piece(mile, today.length))
            self.faded(image, .47, lambda sheet: self.stroke(sheet, rest, WHITE, 3.2))
        self.route(layer, place(today.piece(0, mile)), 8, 5.4)
        start, finish = place(today.at(0)), place(today.at(today.length))
        self.dot(layer, start, 9, WHITE)
        self.dot(layer, finish, 11, GOLD)
        for callout in self.callouts:
            marked = ease((seconds - callout.first) / .4)
            if marked:
                self.dot(layer, place(today.at(callout.mile)), 6.5, WHITE, shown=marked)
        self.dot(layer, place(today.at(mile)), 10, ORANGE, WHITE)
        if shown:
            layer = Image.alpha_composite(layer, self._strip(mile, shown))
        image.alpha_composite(layer.reduce(2))

        words += self._ends(start / scale, finish / scale, cover, shown)
        feet = np.interp(mile, ride.strip_miles, ride.strip) * FEET
        words += [(f"Mile {mile:.1f}   |   {round(feet, -1):,.0f} ft", LABEL, (70, 884, 36, "ls"), WHITE, shown),
                  (self.heading, HEADING, (70, 60, 76, "la"), WHITE, self._heading_shown(seconds, shown))]
        drawing.write(image, words, scale)
        for callout in self.callouts:
            callout.draw(image, place(today.at(callout.mile)), seconds)
        return image.convert("RGB")

    def _heading_shown(self, seconds, shown):
        if "heading_times" not in self.settings:
            return shown
        first, last = self.settings["heading_times"]
        return ease((seconds - first) / .6) * (1 - ease((seconds - last) / .6))

    def _strip(self, mile, shown):
        """The heights of the whole day, filled up to the dot."""
        layer, double = self.layer(), 2 * self.scale
        draw = ImageDraw.Draw(layer)
        draw.rectangle([0, 836 * double, *layer.size], fill=(12, 17, 18, int(165 * shown)))
        miles = self.ride.strip_miles
        points = np.column_stack([70 + 1780 * miles / self.ride.today.length,
                                  1030 - 130 * (self.ride.strip - self.low) / (self.high - self.low)]) * double
        base = 1030 * double

        def fill(points, color):
            outline = [tuple(point) for point in points]
            draw.polygon([*outline, (outline[-1][0], base), (70 * double, base)], fill=color)

        done = points[miles <= mile]
        fill(points, (235, 238, 236, int(60 * shown)))
        if len(done) > 1:
            fill(done, (*ORANGE, int(215 * shown)))
        draw.line([tuple(point) for point in points], fill=(*WHITE, int(210 * shown)), width=int(4 * self.scale))
        self.dot(layer, (done[-1] if len(done) else points[0]) / 2, 8, WHITE, shown=shown)
        return layer

    def _ends(self, start, finish, cover, panel):
        """Names for the start and finish, which give way to callouts, the heading and the strip."""
        words = []
        for key, (x, y), offset, anchor, size, color in (("finish", finish, (-26, 0), "rm", 28, YELLOW),
                                                         ("start", start, (0, 22), "mt", 26, WHITE)):
            end = self.ride.settings.get(key)
            if not end:
                continue
            shown = 1 - cover if x > 1100 else 1
            if key == "finish":
                shown *= clamp((y - (130 if x < 1000 else 30)) / 30) * clamp((x - 250) / 40)
                shown *= 1 - panel * clamp((y - 790) / 40)
            else:
                shown *= (1 - panel * clamp((y - 800) / 40)) * clamp((x - 120) / 40)
            across, down = end.get("offset", offset)
            spot = (x + across, y + down, end.get("size", size), end.get("anchor", anchor))
            words.append((end["text"], LABEL, spot, color, shown))
        return words


class Callout:
    """A framed photo or video, tied by a line to its place on the route."""

    def __init__(self, ride, settings):
        self.scale = ride.scale
        self.title, self.mile = settings["title"], settings["mile"]
        self.first, self.last = settings["from"], settings["to"]
        source = ride.file(settings["source"])
        self.pictures = ([source] if source.suffix.lower() in PHOTOS else
                         extract(source, settings.get("start", 0), self.last - self.first + .5,
                                 ride.path.parent / "callouts"))
        self.ready = {}

    def shown(self, seconds):
        return ease((seconds - self.first) / .35) * (1 - ease((seconds - self.last) / .35))

    def draw(self, image, marker, seconds):
        shown = self.shown(seconds)
        if shown <= 0:
            return
        scale = self.scale
        card = self._card(seconds - self.first)
        size = .92 + .08 * shown
        card = card.resize((int(card.width * size), int(card.height * size)), Image.LANCZOS)
        x, y = int(1480 * scale - card.width / 2), int(425 * scale - card.height / 2)
        line = Image.new("RGBA", image.size)
        ImageDraw.Draw(line).line([*marker, x + 4 * scale, y + card.height / 2], fill=(*WHITE, int(200 * shown)),
                                  width=int(3 * scale))
        image.alpha_composite(line)
        paste_card(image, card, (x, y), (6, 10, 12), shown, scale)

    def _card(self, seconds):
        """The picture for this moment. A video that runs out holds its last."""
        path = self.pictures[min(max(int(seconds * FRAMES_PER_SECOND), 0), len(self.pictures) - 1)]
        if path not in self.ready:
            if len(self.ready) > 40:
                self.ready.clear()
            picture = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
            fit = min(690 * self.scale / picture.width, 470 * self.scale / picture.height)
            self.ready[path] = picture.resize((int(picture.width * fit), int(picture.height * fit)), Image.LANCZOS)
        font = drawing.face(LABEL, 27 * self.scale)
        picture = self.ready[path]
        width = max(picture.width, int(font.getlength(self.title)) + int(16 * self.scale))
        return framed(picture, width, self.title, font, int(48 * self.scale), self.scale)


class Trip(Map):
    """Every day as one growing line, a picture from each, then the title."""

    BETWEEN, DRAWING = 3.1, 2.7  # seconds from one day to the next, and drawing each

    def __init__(self, ride, settings):
        super().__init__(ride, settings)
        pictures = settings["pictures"]
        if len(pictures) != len(ride.days):
            raise MapError(f"a trip of {len(ride.days)} days needs {len(ride.days)} pictures")
        self.title = [settings[key] for key in ("title", "facts", "date")]
        self.starts = [1 + self.BETWEEN * index for index in range(len(ride.days))]
        self.corners = [picture["at"] for picture in pictures]
        self.cards = [self._card(picture) for picture in pictures]

    def _card(self, settings):
        scale = self.scale
        picture = ImageOps.exif_transpose(Image.open(self.ride.file(settings["source"]))).convert("RGB")
        picture = ImageOps.fit(picture, (int(300 * scale), int(169 * scale)), Image.LANCZOS,
                               centering=settings.get("center", (.5, .5)))
        return framed(picture, picture.width, settings["caption"], drawing.face(LABEL, 23 * scale), int(42 * scale),
                      scale)

    def frame(self, seconds):
        days, scale = self.ride.days, self.scale
        image, place = self.moving_view(seconds)
        drawn = [place(day.piece(0, max(steady((seconds - start) / self.DRAWING) * day.length, .5)))
                 for day, start in zip(days, self.starts) if seconds > start]
        shown = [ease((seconds - start - 1.5) / .6) for start in self.starts]

        links = self.layer()
        for day, corner, part in zip(days, self.corners, shown):
            if part > 0:
                middle = place(day.at(day.length / 2)) * 2
                center = (np.array(corner) + (159, 110)) * 2 * scale
                ImageDraw.Draw(links).line([*middle, *center], fill=(*WHITE, int(190 * part)), width=int(5 * scale))
        image.alpha_composite(links.reduce(2))

        layer = self.layer()
        if drawn:
            self.route(layer, np.vstack(drawn), 8, 5.6)
        self.dot(layer, place(days[0].at(0)), 10, WHITE, shown=ease((seconds - .5) / .5))
        for day, start in zip(days, self.starts):
            reached = ease((seconds - start - 2.6) / .4)
            if reached:
                radius, color = (12, GOLD) if day is days[-1] else (7, WHITE)
                self.dot(layer, place(day.at(day.length)), radius, color, shown=reached)
        if drawn and seconds < self.starts[-1] + self.DRAWING + .1:
            self.dot(layer, drawn[-1][-1], 9, ORANGE)
        image.alpha_composite(layer.reduce(2))

        for card, (x, y), part in zip(self.cards, self.corners, shown):
            if part > 0:
                paste_card(image, card, (int(x * scale), int((y + 14 * (1 - part)) * scale)), (5, 9, 11), part, scale)
        self._write_title(image, place, seconds)
        return image.convert("RGB")

    def _write_title(self, image, place, seconds):
        begin, scale = self.starts[-1] + self.BETWEEN + .5, self.scale
        first, second = (ease((seconds - begin - wait) / .9) for wait in (0, 1))
        if first:
            line = Image.new("RGBA", image.size)
            ImageDraw.Draw(line).line([90 * scale, 862 * scale, (90 + 640 * first) * scale, 862 * scale],
                                      fill=(*ORANGE, int(255 * first)), width=int(4 * scale))
            image.alpha_composite(line)
        title, facts, date = self.title
        words = [(title, HEADING, (90, 745, 110, "la"), WHITE, first), (facts, LABEL, (90, 885, 44, "la"), WHITE, second),
                 (date, LABEL, (90, 950, 30, "la"), GRAY, second),
                 ("Elevation: U.S. Geological Survey", LABEL, (1895, 1066, 15, "rd"), (225, 225, 225), .75 * ease(seconds))]
        drawing.write(image, words + self.signs(place, seconds), scale)


def steady(part):
    """Mostly even, with a gentle start and end."""
    return ease(part) * .5 + .5 * clamp(part)


def framed(picture, width, title, font, margin, scale):
    """A white card with a picture above its title."""
    edge = int(9 * scale)
    card = Image.new("RGBA", (width + 2 * edge, picture.height + edge + margin), CARD_PAPER)
    card.paste(picture, (edge + (width - picture.width) // 2, edge))
    ImageDraw.Draw(card).text((card.width / 2, picture.height + edge + margin / 2), title, font=font, fill=CARD_INK,
                              anchor="mm")
    return card


def paste_card(image, card, corner, shadow, shown, scale):
    """Shadow is how far right, how far down, and how soft."""
    (x, y), (right, down, soft) = corner, (value * scale for value in shadow)
    shade = Image.new("RGBA", image.size)
    ImageDraw.Draw(shade).rectangle([x + right, y + down, x + card.width + right, y + card.height + down],
                                    fill=(0, 0, 0, int(150 * shown)))
    image.alpha_composite(shade.filter(ImageFilter.GaussianBlur(soft)))
    card = card.copy()
    card.putalpha(card.getchannel("A").point(lambda value: int(value * shown)))
    image.alpha_composite(card, (x, y))


def extract(source, start, seconds, folder):
    """The frames of a video, saved as pictures. They are kept, and made again if anything changes."""
    changed = source.stat().st_mtime_ns
    key = hashlib.sha256(json.dumps([str(source), changed, start, seconds]).encode()).hexdigest()[:12]
    target = folder / f"{source.stem}-{key}"
    if not target.is_dir():
        making = folder / f"{target.name}.part"
        making.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-i", source, "-an", "-dn", "-t", str(seconds), "-vf",
             "setpts=PTS-STARTPTS,fps=24000/1001,scale=1400:-2:flags=lanczos:out_range=pc:in_color_matrix=bt709:"
             "out_color_matrix=bt601,format=yuvj444p", "-q:v", "2", making / "%03d.jpg"],
            capture_output=True, stdin=subprocess.DEVNULL)
        if result.returncode or not any(making.iterdir()):
            raise MapError(f"{source} has no video at {start} s: {result.stderr.decode().strip()}")
        making.rename(target)
    return sorted(target.glob("*.jpg"))


def fetch(path):
    settings = read_settings(path)
    lines = [read_route(path.parent / name) for name in settings["days"]]
    frame = (Frame(settings["frame"]) if "frame" in settings else
             Frame.around(*(np.concatenate([line[axis] for line in lines]) for axis in (0, 1))))
    relief.fetch(path.parent / "terrain", frame, settings.get("closeup"), settings.get("colors"))


def list_names(ride, path, near):
    """Places in a USGS names file close to today's route, in the order the ride reaches them."""
    frame, today, found = ride.relief.frame, ride.today, []
    try:
        with open(path, encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file, delimiter="|"):
                lat, lon = float(row["prim_lat_dec"] or 0), float(row["prim_long_dec"] or 0)
                if not lat:
                    continue
                place = frame.units([lat], [lon])[0]
                away = np.hypot(*(today.points - place).T)
                miles = away.min() * frame.miles_per_unit()
                if miles <= near and (place >= 0).all() and (place <= relief.UNITS).all():
                    found.append((today.miles[away.argmin()], miles, row["feature_name"], row["feature_class"], lat, lon))
    except (OSError, KeyError) as error:
        raise MapError(f"{path} is not a USGS names file: {error}") from error
    for mile, miles, name, kind, lat, lon in sorted(found):
        print(f"mile {mile:5.1f}  {miles:4.1f} away  [{lat}, {lon}]  {name} ({kind})")


def start_worker(settings, name, width):
    global worker
    worker = Ride(settings, width).map(name)


def draw(seconds):
    return worker.frame(seconds)


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Draw animated maps of a ride.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, extras in (("fetch", ()), ("names", ("names",)), ("still", ("map", "times")), ("video", ("map", "out"))):
        command = commands.add_parser(name)
        command.add_argument("settings", type=Path)
        for extra in extras:
            command.add_argument(extra)
        if name == "names":
            command.add_argument("--near", type=float, default=5, help="miles from the route")
        if name in ("still", "video"):
            command.add_argument("--width", type=int)
    options = parser.parse_args(arguments)

    try:
        if options.command == "fetch":
            fetch(options.settings)
            print("saved the ground")
            return 0
        if options.command == "names":
            list_names(Ride(options.settings), options.names, options.near)
            return 0
        # Reads everything once here, so problems and callout videos are dealt with before the workers start.
        view = Ride(options.settings, options.width).map(options.map)
        with Pool(output.JOBS, start_worker, (options.settings, options.map, options.width)) as pool:
            if options.command == "still":
                output.save_stills(pool, draw, options.times, options.settings.parent / "stills", options.map)
            else:
                output.save_video(pool, draw, view.seconds, view.size, view.scale, options.out)
    except MapError as error:
        print(f"flat_map: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
