"""The flat maps in their upright shape, for phones. The words are larger, and callouts sit in the middle."""
import numpy as np
from PIL import ImageDraw

import drawing
from drawing import HEADING, LABEL, ORANGE, WHITE, YELLOW, clamp, ease
from relief import mercator
from wide_maps import CREDIT, GRAY, PALE, CalloutStyle, Follow, Map, Overview, Trip


class Tall(Map):
    SHAPE, SIZE, SHADOW = "tall", (1080, 1920), drawing.STRONG
    SIGN = 38

    def tags(self, layer, place, names, cover=0, panel=0, heading=0):
        """Mark named places, and return their words, which go below them."""
        words, draw = [], ImageDraw.Draw(layer)
        for name, shown in names:
            point = place(name["place"])
            x, y = point / self.scale
            peak = name["kind"] == "peak"
            shown *= clamp((x - 30) / 25) * clamp((1050 - x) / 25) * clamp((y - 230) / 40) * clamp((1500 - y) / 40)
            shown *= 1 - panel * clamp((y - 1170) / 40)
            if 340 < y < 990:
                shown *= 1 - cover
            if y < 430:
                shown *= 1 - heading
            if shown <= .01:
                continue
            if peak:
                for size, color in ((36, (18, 24, 28)), (24, WHITE)):
                    size, (left, top) = size * self.scale, point * 2
                    draw.polygon([(left, top - size), (left + size, top + size * .72), (left - size, top + size * .72)],
                                 fill=(*color, int(255 * shown)))
            else:
                self.dot(layer, point, 7, PALE, shown=shown)
            size, color = (32, WHITE) if peak else (30, PALE)
            half = drawing.face(LABEL, size).getlength(name["text"]) / 2
            words.append((name["text"], LABEL, (min(max(x, half + 24), 1056 - half), y + 18, size, "ma"), color, shown))
        return words

    def sign_spot(self, x, y, across, down, shown):
        """Signs stay inside the picture, even when their place is at its edge."""
        return min(max(x + across, 50), 1050), y + down, shown


class TallOverview(Tall, Overview):
    """The distance is the title. An outline of the state shows where the ride is."""

    EARLIER, TODAY = (10, 6.6), (10, 6.6)
    FADED, FADED_STRENGTH, FADE = 6, .55, .7
    DOTS = {"first": 12, "moving": 12, "start": 14, "finish": 14}
    DOTS_LEAD = (.2, .1, .1)

    def read_title(self, settings):
        self.title = settings["title"], settings["facts"]
        self.title_top = settings.get("title_top", 280)
        self.locator = settings.get("locator")

    def draw_behind(self, image, seconds):
        pass

    def draw_beside(self, layer, seconds):
        """The state's outline, with a dot for the ride."""
        shown = ease((seconds - .6) / .6)
        if not self.locator or not shown:
            return
        frame = self.ride.relief.frame
        ride = self.locator.get("at") or frame.lat_lon((1920, 1080))
        lats, lons = zip(*self.locator["outline"], ride)
        x, y = mercator(lats, lons)
        x, y = x - x.min(), y.max() - y
        fit = min(200 / x.max(), 150 / y.max())
        points = (np.column_stack([x, y]) * fit + (90, 1400)) * self.scale
        outline = [tuple(point * 2) for point in points[:-1]]
        draw = ImageDraw.Draw(layer)
        draw.polygon(outline, fill=(12, 17, 18, int(170 * shown)))
        draw.line(outline + outline[:2], fill=(*WHITE, int(235 * shown)), width=int(7 * self.scale), joint="curve")
        self.dot(layer, points[-1], 11, ORANGE, WHITE, shown)

    def title_words(self, seconds):
        start, (title, facts) = self.today["start"], self.title
        words = [(title, HEADING, (540, self.title_top, 150, "ma"), WHITE, ease((seconds - start) / .5)),
                 (facts, LABEL, (540, self.title_top + 150, 58, "ma"), YELLOW, ease((seconds - start - .4) / .5)),
                 (CREDIT, LABEL, (90, 1563, 20, "la"), (225, 225, 225), .7)]
        if self.locator:
            shown = ease((seconds - .6) / .6)
            words += [(self.locator["title"], LABEL, (315, 1425, 42, "la"), WHITE, shown),
                      (self.locator["subtitle"], LABEL, (315, 1479, 36, "la"), GRAY, shown)]
        return words


class TallFollow(Tall, Follow):
    ZOOM = 1.8
    ROUTE, EARLIER, REST = (12, 8), 6, 5
    CALLOUT = CalloutStyle(center=(540, 685), largest=(890, 560), edge=12, margin=66, padding=24, text=40, fade=.3,
                           line=(5, 210), joins="bottom", shadow=(8, 14, 16, 160))
    DOTS = {"start": 12, "finish": 14, "callout": 9, "moving": 14, "strip": 10}
    PANEL_IN = (.4, .6)
    STRIP = (70, 1010, 1370, 1480)
    STRIP_LINE, STRIP_FILL = 5, 220
    READOUT = (70, 1335, 54, "ls")
    HEADING_AT, HEADING_FADE = (540, 235, 118, "ma"), .5

    def only_heading(self, text):
        return {"text": text, "from": .5, "to": self.seconds + 1}

    def shift(self):
        """Keep the dot below the callouts."""
        return self.settings.get("shift", (.02, -.12))

    def heading_shown(self, seconds):
        return max(word[-1] for word in self.heading_words(seconds))

    def draw_panel(self, draw, size, double, shown):
        draw.rounded_rectangle([40 * double, 1250 * double, 1040 * double, 1510 * double], radius=22 * double,
                               fill=(12, 17, 18, int(200 * shown)))

    def ends(self, start, finish, cover, panel):
        """Names go to whichever side has room."""
        words = []
        for key, (x, y), across, down, size, line, color in (("finish", finish, 24, -18, 40, "s", YELLOW),
                                                             ("start", start, 28, 14, 38, "a", WHITE)):
            end = self.ride.settings.get(key)
            if not end:
                continue
            shown = clamp((y - 470) / 40) * clamp((1180 - y) / 40) * clamp((x - 40) / 40) * clamp((1040 - x) / 40)
            if y < 990:
                shown *= 1 - cover
            side, across = ("l", across) if x < 340 else ("r", -across)
            words.append((end["text"], LABEL, (x + across, y + down, size, side + line), color, shown))
        return words


class TallTrip(Tall, Trip):
    FIRST, BETWEEN, DRAWING = .3, 1.55, 1.4
    PICTURE_IN, FINISH_IN = (.7, .4), (1.35, .3)
    TITLE_WAIT, TITLE_NEXT, TITLE_FADE = .5, .6, .6
    TITLE = ("title", "facts")
    LINGER = 0
    ROUTE, LINK = (10, 6.6), (6, 200)
    DOTS = {"first": 12, "stop": 9, "finish": 15, "moving": 12}
    CAPTION = 30

    def write_title(self, image, seconds, first, second):
        title, facts = self.title
        return [(title, HEADING, (540, 235, 132, "ma"), WHITE, first),
                (facts, LABEL, (540, 378, 60, "ma"), YELLOW, second),
                ("Elevation: U.S. Geological Survey", LABEL, (90, 1563, 20, "la"), (225, 225, 225), .7 * ease(seconds))]
