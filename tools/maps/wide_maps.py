"""Three types of flat map, in their widescreen shape. tall_maps.py has the upright ones, day_map.py another."""
import dataclasses
import hashlib
import json
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

import drawing
from drawing import GOLD, HEADING, INK, LABEL, ORANGE, WHITE, YELLOW, clamp, ease
from ground import MapError
from output import FRAMES_PER_SECOND

FEET = 3.28084
CREDIT = "Elevation and place names: U.S. Geological Survey"
PALE = (214, 232, 240)
GRAY = (220, 226, 230)
CARD_PAPER = (250, 250, 248, 255)
CARD_INK = (24, 30, 34, 255)
PHOTOS = {".jpg", ".jpeg", ".png"}


class Map:
    """Each frame depends only on its time. Positions, sizes and widths are for a picture of the size in SIZE."""

    SHAPE, SIZE, SHADOW = "wide", (1920, 1080), drawing.SOFT
    SIGN = 26  # text size

    def __init__(self, ride, settings):
        self.ride, self.settings = ride, settings
        width = ride.width or self.SIZE[0]
        self.size = (width, width * self.SIZE[1] // self.SIZE[0])
        self.scale = width / self.SIZE[0]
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

    def view(self, center, width):
        return self.ride.relief.view(center, width, self.size, self.SHAPE)

    def write(self, image, words):
        drawing.write(image, words, self.scale, self.SHADOW)

    def moving_view(self, seconds):
        """The view between the map's first and last."""
        view = self.settings["view"]
        part = ease((seconds - view["start"]) / view["length"])
        x, y, width = (first + (last - first) * part for first, last in zip(view["from"], view["to"]))
        return self.view((x, y), width)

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
            spot = {"right": (x + 19, y, size, "lm"), "left": (x - 19, y, size, "rm"),
                    "below": (x + 8, y + 13, 21, "rt")}
            words.append((name["text"], LABEL, spot[side], color, shown))
        return words

    def signs(self, place, seconds):
        """Words tied to a part of a day, such as huts and day numbers."""
        words = []
        for sign in self.settings.get("places", []):
            day = self.ride.days[sign["day"] - 1]
            x, y = place(day.at(sign["part"] * day.length)) / self.scale
            shown = ease((seconds - sign["in"]) / .5) * sign.get("strength", 1)
            across, down = sign.get("offset", (24, 0))
            x, y, shown = self.sign_spot(x, y, across, down, shown)
            last = sign["day"] == len(self.ride.days) and sign["part"] == 1
            words.append((sign["text"], LABEL, (x, y, sign.get("size", self.SIGN), sign.get("anchor", "lm")),
                          YELLOW if last else WHITE, shown))
        return words

    def sign_spot(self, x, y, across, down, shown):
        """Signs leave as their place nears the edge."""
        inside = clamp((x - 60) / 60) * clamp((1860 - x) / 60) * clamp((1050 - y) / 40)
        return x + across, y + down, shown * inside


class Overview(Map):
    """The earlier days draw and fade, then today's route draws, with a title at the start."""

    EARLIER, TODAY = (7, 4.6), (8, 5.4)  # widths of the white edge and the orange line
    FADED, FADED_STRENGTH, FADE = 4.2, .5, 1.4  # the earlier days once faded, and seconds to fade
    DOTS = {"first": 9, "moving": 9, "start": 11, "finish": 11}
    DOTS_LEAD = (.4, .2, .1)  # seconds the dots for the first start, today's start and today's finish come early

    def __init__(self, ride, settings):
        super().__init__(ride, settings)
        self.names = [(ride.name(key), time) for key, time in settings.get("names", {}).items()]
        self.read_title(settings)
        self.today = settings["today"]
        self.earlier = settings["earlier"] if ride.earlier else None
        end = self.today["start"] + self.today["length"]
        before = self.earlier or {"start": self.today["start"], "length": 0}
        self.dots = settings.get("dots") or [
            time - lead for time, lead in
            zip((before["start"], before["start"] + before["length"], end), self.DOTS_LEAD)]

    def read_title(self, settings):
        self.title = [settings[key] for key in ("title", "subtitle", "date", "facts")]
        self.title_out = settings["title_out"]

    def title_shown(self, seconds):
        return 1 - ease((seconds - self.title_out) / .8)

    def frame(self, seconds):
        ride = self.ride
        image, place = self.moving_view(seconds)
        self.draw_behind(image, seconds)

        layer = self.layer()
        words = self.tags(layer, place, [(name, ease((seconds - time) / .6)) for name, time in self.names])
        first, here, there = (ease((seconds - time) / length) for time, length in zip(self.dots, (.6, .5, .5)))
        if self.earlier:
            self._draw_earlier(image, layer, place, seconds, first)
        part = (seconds - self.today["start"]) / self.today["length"]
        reached = ride.today.length * steady(part)
        if reached > .02:
            self.route(layer, place(ride.today.piece(0, reached)), *self.TODAY)
        if here:
            self.dot(layer, place(ride.today.at(0)), self.DOTS["start"], WHITE, shown=here)
        if 0 < part < 1:
            self.dot(layer, place(ride.today.at(reached)), self.DOTS["moving"], ORANGE)
        if there:
            self.dot(layer, place(ride.today.at(ride.today.length)), self.DOTS["finish"] + 8 * (1 - there), GOLD,
                     shown=there)
        self.draw_beside(layer, seconds)
        image.alpha_composite(layer.reduce(2))

        self.write(image, words + self.title_words(seconds) + self.signs(place, seconds))
        image = image.convert("RGB")
        if self.settings.get("from_black") and seconds < .6:
            image = Image.blend(Image.new("RGB", image.size), image, ease(seconds / .6))
        return image

    def draw_beside(self, layer, seconds):
        """The line under the title."""
        length, shown = 665 * ease((seconds - .5) / .8), self.title_shown(seconds)
        if length and shown:
            scale = self.scale
            ImageDraw.Draw(layer).line([(180 * scale, 1782 * scale), ((90 + length) * 2 * scale, 1782 * scale)],
                                       fill=(*ORANGE, int(255 * shown)), width=int(8 * scale))

    def title_words(self, seconds):
        lines = [ease((seconds - start) / length) * self.title_shown(seconds)
                 for start, length in ((.5, .8), (1, .8), (1.6, .7))]
        name, subtitle, date, facts = self.title
        return [(name, HEADING, (90, 660, 100, "la"), WHITE, lines[0]),
                  (subtitle, LABEL, (90, 770, 42, "la"), WHITE, lines[1]),
                  (date, LABEL, (90, 830, 33, "la"), GRAY, lines[1]),
                  (facts, LABEL, (90, 911, 33, "la"), WHITE, lines[2]),
                  (CREDIT, LABEL, (1895, 1060, 15, "rd"), (225, 225, 225), .75 * lines[1])]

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
        return ease((seconds - self.earlier["fade"]) / self.FADE)

    def _draw_earlier(self, image, layer, place, seconds, first):
        earlier = self.ride.earlier
        part = (seconds - self.earlier["start"]) / self.earlier["length"]
        reached = earlier.length * steady(part)
        fade = self._fade(seconds)
        if reached > 5:
            points = place(earlier.piece(0, reached))
            self.faded(image, self.FADED_STRENGTH * fade, lambda sheet: self.stroke(sheet, points, WHITE, self.FADED))
            self.faded(image, 1 - fade, lambda sheet: self.route(sheet, points, *self.EARLIER))
        if first:
            self.dot(layer, place(earlier.at(0)), self.DOTS["first"], WHITE, shown=first * (1 - .35 * fade))
        if 0 < part < 1:
            self.dot(layer, place(earlier.at(reached)), self.DOTS["moving"], ORANGE)

    def draw_behind(self, image, seconds):
        """Darken the lower left, behind the title."""
        shown = self.title_shown(seconds)
        if shown <= 0:
            return
        across, down = np.arange(96) / 96, np.arange(54)[:, None] / 54
        dark = 150 * shown * np.clip((.56 - across) / .16, 0, 1) * np.clip((down - .42) / .16, 0, 1)
        mask = Image.fromarray(dark.astype("u1")).resize(image.size, Image.BICUBIC)
        image.paste(Image.new("RGBA", image.size, (8, 14, 16, 255)), (0, 0), mask)


@dataclasses.dataclass(frozen=True)
class CalloutStyle:
    center: tuple
    largest: tuple  # width and height of the picture
    edge: int
    margin: int  # below the picture, for the title
    padding: int  # beside a title wider than the picture
    text: int
    fade: float
    line: tuple  # width and strength
    joins: str  # where the line meets the card: left or bottom
    shadow: tuple  # right, down, blur and darkness


class Moving(Map):
    """A dot that moves along today's route, with callouts tied to it."""

    DOTS = {"callout": 6.5, "moving": 10}

    def __init__(self, ride, settings):
        super().__init__(ride, settings)
        self.times, self.miles = zip(*settings["dot"])
        if list(self.times) != sorted(set(self.times)):
            raise MapError("dot times must go up")
        self.callouts = [Callout(ride, callout, self.scale, self.CALLOUT) for callout in settings.get("callouts", [])]

    def mile(self, seconds):
        """Averaged over a second, so the dot eases between speeds."""
        return float(np.mean(np.interp(seconds + np.arange(-.5, .51, .05), self.times, self.miles)))

    def cover(self, seconds):
        """How much names must give way to a callout."""
        return max([callout.shown(seconds) for callout in self.callouts], default=0)

    def draw_ahead(self, image, place, mile, earlier, rest):
        """The earlier days and the rest of today, faded to these strengths."""
        today = self.ride.today
        if self.ride.earlier:
            before = place(self.ride.earlier.points)
            self.faded(image, earlier, lambda sheet: self.stroke(sheet, before, WHITE, self.EARLIER))
        if mile < today.length - .01:
            points = place(today.piece(mile, today.length))
            self.faded(image, rest, lambda sheet: self.stroke(sheet, points, WHITE, self.REST))

    def mark_callouts(self, layer, place, seconds):
        for callout in self.callouts:
            marked = ease((seconds - callout.first) / .4)
            if marked:
                self.dot(layer, place(self.ride.today.at(callout.mile)), self.DOTS["callout"], WHITE, shown=marked)

    def draw_callouts(self, image, place, seconds):
        for callout in self.callouts:
            callout.draw(image, place(self.ride.today.at(callout.mile)), seconds)


class Follow(Moving):
    """Close to today's route, following the dot, with callouts and an elevation strip."""

    ZOOM = 2.4  # seconds to move in
    ROUTE, EARLIER, REST = (8, 5.4), 4, 3.2  # line widths
    CALLOUT = CalloutStyle(center=(1480, 425), largest=(690, 470), edge=9, margin=48, padding=16, text=27, fade=.35,
                           line=(3, 200), joins="left", shadow=(6, 10, 12, 150))
    DOTS = {"start": 9, "finish": 11, "callout": 6.5, "moving": 10, "strip": 8}
    PANEL_IN = (.8, .8)  # when the strip starts to appear, and how long it takes
    STRIP = (70, 1850, 900, 1030)  # left, right, top and bottom of the heights
    STRIP_LINE, STRIP_FILL = 4, 215
    READOUT = (70, 884, 36, "ls")
    HEADING_AT, HEADING_FADE = (70, 60, 76, "la"), .6

    def __init__(self, ride, settings):
        super().__init__(ride, settings)
        self.first, self.width = settings["start"], settings["width"]
        self.headings = settings.get("headings") or [self.only_heading(settings["heading"])]
        self.names = [ride.name(key) for key in settings.get("names", ride.names)]
        low, high = ride.strip.min(), ride.strip.max()
        room = max(high - low, 50) * .15
        self.low, self.high = ride.settings.get("heights", (low - room, high + room))

    def only_heading(self, text):
        return {"text": text, "from": None}

    def shift(self):
        """Leave room on the right for callouts, and below for the strip."""
        return self.settings.get("shift", (.2 if self.callouts else 0, .05))

    def camera(self, seconds):
        x, y, width = self.first
        closer = ease(seconds / self.ZOOM)
        around = np.mean([self.ride.today.at(self.mile(seconds + shift)) for shift in np.arange(-.9, .91, .15)], axis=0)
        width = np.exp(np.log(width) * (1 - closer) + np.log(self.width) * closer)
        target = around + np.array(self.shift()) * width
        return np.array([x, y]) * (1 - closer) + target * closer, width

    def frame(self, seconds):
        ride, today, scale = self.ride, self.ride.today, self.scale
        image, place = self.view(*self.camera(seconds))
        mile = self.mile(seconds)
        shown = self.panel_shown(seconds) if self.settings.get("strip", True) else 0
        named = ease((seconds - self.settings.get("names_from", -1)) / .5)
        cover = self.cover(seconds)

        layer = self.layer()
        words = self.tags(layer, place, [(name, named) for name in self.names], cover, shown,
                          self.heading_shown(seconds))
        self.draw_ahead(image, place, mile, .45, .47)
        self.route(layer, place(today.piece(0, mile)), *self.ROUTE)
        start, finish = place(today.at(0)), place(today.at(today.length))
        self.dot(layer, start, self.DOTS["start"], WHITE)
        self.dot(layer, finish, self.DOTS["finish"], GOLD)
        self.mark_callouts(layer, place, seconds)
        self.dot(layer, place(today.at(mile)), self.DOTS["moving"], ORANGE, WHITE)
        if shown:
            layer = Image.alpha_composite(layer, self._strip(mile, shown))
        image.alpha_composite(layer.reduce(2))

        words += [(*word, part * named) for *word, part in self.ends(start / scale, finish / scale, cover, shown)]
        feet = np.interp(mile, ride.strip_miles, ride.strip) * FEET
        words += [(f"Mile {mile:.1f}   |   {round(feet, -1):,.0f} ft", LABEL, self.READOUT, WHITE, shown)]
        self.write(image, words + self.heading_words(seconds))
        self.draw_callouts(image, place, seconds)
        return image.convert("RGB")

    def panel_shown(self, seconds):
        first, length = self.PANEL_IN
        return ease((seconds - first) / length)

    def heading_shown(self, seconds):
        """How much names must give way to the heading. On wide maps its corner is always kept clear."""
        return 1

    def heading_words(self, seconds):
        """A single heading comes with the strip and stays. Several take turns."""
        words = []
        for heading in self.headings:
            shown = self.panel_shown(seconds)
            if heading["from"] is not None:
                shown = (ease((seconds - heading["from"]) / self.HEADING_FADE)
                         * (1 - ease((seconds - heading["to"]) / self.HEADING_FADE)))
            words.append((heading["text"], HEADING, self.HEADING_AT, WHITE, shown))
        return words

    def _strip(self, mile, shown):
        """The heights of the whole day, filled up to the dot."""
        layer, double = self.layer(), 2 * self.scale
        draw = ImageDraw.Draw(layer)
        self.draw_panel(draw, layer.size, double, shown)
        left, right, top, base = self.STRIP
        miles = self.ride.strip_miles
        points = np.column_stack([left + (right - left) * miles / self.ride.today.length,
                                  base - (base - top) * (self.ride.strip - self.low) / (self.high - self.low)]) * double
        left, base = left * double, base * double

        def fill(points, color):
            outline = [tuple(point) for point in points]
            draw.polygon([*outline, (outline[-1][0], base), (left, base)], fill=color)

        done = points[miles <= mile]
        fill(points, (235, 238, 236, int(60 * shown)))
        if len(done) > 1:
            fill(done, (*ORANGE, int(self.STRIP_FILL * shown)))
        draw.line([tuple(point) for point in points], fill=(*WHITE, int(210 * shown)),
                  width=int(self.STRIP_LINE * self.scale))
        self.dot(layer, (done[-1] if len(done) else points[0]) / 2, self.DOTS["strip"], WHITE, shown=shown)
        return layer

    def draw_panel(self, draw, size, double, shown):
        draw.rectangle([0, 836 * double, *size], fill=(12, 17, 18, int(165 * shown)))

    def ends(self, start, finish, cover, panel):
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

    def __init__(self, ride, settings, scale, style):
        self.scale, self.style = scale, style
        self.title, self.mile = settings["title"], settings["mile"]
        self.first, self.last = settings["from"], settings["to"]
        source = ride.file(settings["source"])
        self.pictures = ([source] if source.suffix.lower() in PHOTOS else
                         extract(source, settings.get("start", 0), self.last - self.first + .5,
                                 ride.path.parent / "callouts"))
        self.ready = {}

    def shown(self, seconds):
        return ease((seconds - self.first) / self.style.fade) * (1 - ease((seconds - self.last) / self.style.fade))

    def draw(self, image, marker, seconds):
        shown = self.shown(seconds)
        if shown <= 0:
            return
        scale, style = self.scale, self.style
        card = self._card(seconds - self.first)
        size = .92 + .08 * shown
        card = card.resize((int(card.width * size), int(card.height * size)), Image.LANCZOS)
        x, y = (int(middle * scale - side / 2) for middle, side in zip(style.center, card.size))
        end = ((x + 4 * scale, y + card.height / 2) if style.joins == "left" else
               (style.center[0] * scale, y + card.height - 6 * scale))
        line = Image.new("RGBA", image.size)
        ImageDraw.Draw(line).line([*marker, *end], fill=(*WHITE, int(style.line[1] * shown)),
                                  width=int(style.line[0] * scale))
        image.alpha_composite(line)
        paste_card(image, card, (x, y), style.shadow, shown, scale)

    def _card(self, seconds):
        """The picture for this moment. A video that runs out holds its last."""
        path = self.pictures[min(max(int(seconds * FRAMES_PER_SECOND), 0), len(self.pictures) - 1)]
        if path not in self.ready:
            if len(self.ready) > 40:
                self.ready.clear()
            picture = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
            fit = min(side * self.scale / length for side, length in zip(self.style.largest, picture.size))
            self.ready[path] = picture.resize((int(picture.width * fit), int(picture.height * fit)), Image.LANCZOS)
        font = drawing.face(LABEL, self.style.text * self.scale)
        picture = self.ready[path]
        width = max(picture.width, int(font.getlength(self.title)) + int(self.style.padding * self.scale))
        return framed(picture, width, self.title, font, int(self.style.margin * self.scale), self.scale,
                      self.style.edge)


class Trip(Map):
    """Every day as one growing line, a picture from each, then the title."""

    FIRST, BETWEEN, DRAWING = 1, 3.1, 2.7  # seconds to the first day, from one day to the next, and drawing each
    PICTURE_IN, FINISH_IN = (1.5, .6), (2.6, .4)  # when each starts to appear in its day, and how long it takes
    TITLE_WAIT, TITLE_NEXT, TITLE_FADE = .9, 1, .9  # after the last day, then for the second line
    TITLE = ("title", "facts", "date")
    LINGER = .1  # seconds the moving dot stays at the end
    ROUTE, LINK = (8, 5.6), (5, 190)
    DOTS = {"first": 10, "stop": 7, "finish": 12, "moving": 9}
    CAPTION = 23

    def __init__(self, ride, settings):
        super().__init__(ride, settings)
        pictures = settings["pictures"]
        if len(pictures) != len(ride.days):
            raise MapError(f"a trip of {len(ride.days)} days needs {len(ride.days)} pictures")
        self.title = [settings[key] for key in self.TITLE]
        self.starts = [self.FIRST + self.BETWEEN * index for index in range(len(ride.days))]
        self.corners = [picture["at"] for picture in pictures]
        self.cards = [self._card(picture) for picture in pictures]

    def _card(self, settings):
        scale = self.scale
        picture = ImageOps.exif_transpose(Image.open(self.ride.file(settings["source"]))).convert("RGB")
        picture = ImageOps.fit(picture, (int(300 * scale), int(169 * scale)), Image.LANCZOS,
                               centering=settings.get("center", (.5, .5)))
        font = drawing.face(LABEL, self.CAPTION * scale)
        return framed(picture, picture.width, settings["caption"], font, int(42 * scale), scale)

    def frame(self, seconds):
        days, scale = self.ride.days, self.scale
        image, place = self.moving_view(seconds)
        drawn = [place(day.piece(0, max(steady((seconds - start) / self.DRAWING) * day.length, .5)))
                 for day, start in zip(days, self.starts) if seconds > start]
        shown = [ease((seconds - start - self.PICTURE_IN[0]) / self.PICTURE_IN[1]) for start in self.starts]

        links = self.layer()
        for day, corner, part in zip(days, self.corners, shown):
            if part > 0:
                middle = place(day.at(day.length / 2)) * 2
                center = (np.array(corner) + (159, 110)) * 2 * scale
                ImageDraw.Draw(links).line([*middle, *center], fill=(*WHITE, int(self.LINK[1] * part)),
                                           width=int(self.LINK[0] * scale))
        image.alpha_composite(links.reduce(2))

        layer = self.layer()
        if drawn:
            self.route(layer, np.vstack(drawn), *self.ROUTE)
        self.dot(layer, place(days[0].at(0)), self.DOTS["first"], WHITE, shown=ease((seconds - .5) / .5))
        for day, start in zip(days, self.starts):
            reached = ease((seconds - start - self.FINISH_IN[0]) / self.FINISH_IN[1])
            if reached:
                radius, color = (self.DOTS["finish"], GOLD) if day is days[-1] else (self.DOTS["stop"], WHITE)
                self.dot(layer, place(day.at(day.length)), radius, color, shown=reached)
        if drawn and seconds < self.starts[-1] + self.DRAWING + self.LINGER:
            self.dot(layer, drawn[-1][-1], self.DOTS["moving"], ORANGE)
        image.alpha_composite(layer.reduce(2))

        for card, (x, y), part in zip(self.cards, self.corners, shown):
            if part > 0:
                paste_card(image, card, (int(x * scale), int((y + 14 * (1 - part)) * scale)), (5, 9, 11, 150), part,
                           scale)
        begin = self.starts[-1] + self.DRAWING + self.TITLE_WAIT
        first, second = (ease((seconds - begin - wait) / self.TITLE_FADE) for wait in (0, self.TITLE_NEXT))
        words = self.write_title(image, seconds, first, second)
        self.write(image, words + self.signs(place, seconds))
        return image.convert("RGB")

    def write_title(self, image, seconds, first, second):
        """Draw the line under the title, and return the words."""
        scale = self.scale
        if first:
            line = Image.new("RGBA", image.size)
            ImageDraw.Draw(line).line([90 * scale, 862 * scale, (90 + 640 * first) * scale, 862 * scale],
                                      fill=(*ORANGE, int(255 * first)), width=int(4 * scale))
            image.alpha_composite(line)
        title, facts, date = self.title
        return [(title, HEADING, (90, 745, 110, "la"), WHITE, first),
                (facts, LABEL, (90, 885, 44, "la"), WHITE, second),
                (date, LABEL, (90, 950, 30, "la"), GRAY, second),
                ("Elevation: U.S. Geological Survey", LABEL, (1895, 1066, 15, "rd"),
                 (225, 225, 225), .75 * ease(seconds))]


def steady(part):
    """Mostly even, with a gentle start and end."""
    return ease(part) * .5 + .5 * clamp(part)


def framed(picture, width, title, font, margin, scale, edge=9):
    """A white card with a picture above its title."""
    edge = int(edge * scale)
    card = Image.new("RGBA", (width + 2 * edge, picture.height + edge + margin), CARD_PAPER)
    card.paste(picture, (edge + (width - picture.width) // 2, edge))
    ImageDraw.Draw(card).text((card.width / 2, picture.height + edge + margin / 2), title, font=font, fill=CARD_INK,
                              anchor="mm")
    return card


def paste_card(image, card, corner, shadow, shown, scale):
    """Shadow is how far right, how far down, how soft and how dark."""
    (x, y), (right, down, soft), dark = corner, (value * scale for value in shadow[:3]), shadow[3]
    shade = Image.new("RGBA", image.size)
    ImageDraw.Draw(shade).rectangle([x + right, y + down, x + card.width + right, y + card.height + down],
                                    fill=(0, 0, 0, int(dark * shown)))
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
