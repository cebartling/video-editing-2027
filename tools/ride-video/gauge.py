"""The grade or the elevation chart over a riding clip, in the look of the maps. Widescreen only."""
import json
from bisect import bisect_right

from PIL import Image, ImageDraw

from pictures import HEADING, LABEL, WHITE, write
from drawing import ORANGE, dot, layer  # found by way of pictures

KINDS = ("grade", "chart")
KEYS = ("miles", "feet", "grades")
# The same places as the strip on the maps that follow the route.
PANEL_TOP, READOUT = 836, (70, 884, 36, "ls")
LEFT, RIGHT, TOP, BASE = 70, 1850, 900, 1030
DARK = (12, 17, 18)
BOX = (46, 922, 262, 1046)


class GaugeError(Exception):
    """A profile that cannot be used."""


class Profile:
    """Heights and grades along a ride."""

    def __init__(self, data, path=None):
        self.miles, self.feet, self.grades = (data[key] for key in KEYS)
        self.path = path
        low, high = min(self.feet), max(self.feet)
        room = max(high - low, 164) * .15
        self.low, self.high = low - room, high + room

    @classmethod
    def read(cls, path):
        try:
            data = json.loads(path.read_text())
        except json.JSONDecodeError as error:
            raise GaugeError(f"{path.name} is not valid JSON: {error}") from error
        for key in KEYS:
            if not data.get(key):
                raise GaugeError(f"{path.name}: {key} is missing")
        if len({len(data[key]) for key in KEYS}) > 1 or len(data["miles"]) < 2:
            raise GaugeError(f"{path.name}: miles, feet and grades must have the same length, and at least 2 points")
        return cls(data, path)

    def at(self, mile):
        """The height in feet and the grade in percent."""
        after = min(max(bisect_right(self.miles, mile), 1), len(self.miles) - 1)
        first, last = self.miles[after - 1], self.miles[after]
        part = min(max((mile - first) / (last - first), 0), 1)
        return tuple(values[after - 1] + (values[after] - values[after - 1]) * part
                     for values in (self.feet, self.grades))


class Gauge:
    """Pictures of a gauge for one shot. The numbers change once a second, so they can be read."""

    def __init__(self, kind, profile, miles, seconds, layout):
        self.kind, self.profile, self.miles, self.seconds = kind, profile, miles, seconds
        self.size, self.scale, self.shadow = layout.size, layout.scale, layout.shadow
        self.drawn = {}

    def picture(self, second):
        second = int(max(second, 0))
        if second not in self.drawn:
            first, last = self.miles
            mile = first + (last - first) * min(second / self.seconds, 1)
            self.drawn[second] = self._chart(mile) if self.kind == "chart" else self._grade(mile)
        return self.drawn[second]

    def _grade(self, mile):
        sheet, double = layer(self.size), 2 * self.scale
        ImageDraw.Draw(sheet).rounded_rectangle([value * double for value in BOX], 14 * double, fill=(*DARK, 150))
        image = sheet.reduce(2)
        write(image, [("GRADE", LABEL, (70, 962, 25, "ls"), WHITE, .85),
                      (readout(self.profile.at(mile)[1]), HEADING, (70, 1032, 78, "ls"), WHITE, 1)],
              self.scale, self.shadow)
        return image

    def _chart(self, mile):
        profile, double = self.profile, 2 * self.scale
        sheet = layer(self.size)
        draw = ImageDraw.Draw(sheet)
        draw.rectangle([0, PANEL_TOP * double, *sheet.size], fill=(*DARK, 185))
        points = [self._place(mile, feet) for mile, feet in zip(profile.miles, profile.feet)]
        feet, grade = profile.at(mile)
        here = self._place(mile, feet)
        self._fill(draw, points, (235, 238, 236, 80))
        self._fill(draw, [point for point in points if point[0] < here[0]] + [here], (*ORANGE, 230))
        draw.line([(x * double, y * double) for x, y in points], fill=(*WHITE, 210), width=int(4 * self.scale))
        dot(sheet, [value * self.scale for value in here], 8, WHITE, self.scale)
        image = sheet.reduce(2)
        write(image, [(f"Mile {mile:.1f}   |   {round(feet, -1):,.0f} ft   |   {readout(grade)} grade", LABEL, READOUT,
                       WHITE, 1)], self.scale, self.shadow)
        return image

    def _place(self, mile, feet):
        profile = self.profile
        return (LEFT + (RIGHT - LEFT) * mile / profile.miles[-1],
                BASE - (BASE - TOP) * (feet - profile.low) / (profile.high - profile.low))

    def _fill(self, draw, points, color):
        if len(points) > 1:
            outline = [*points, (points[-1][0], BASE), (points[0][0], BASE)]
            draw.polygon([(x * 2 * self.scale, y * 2 * self.scale) for x, y in outline], fill=color)


def readout(grade):
    """One decimal, with a sign unless it is level."""
    grade = round(grade, 1)
    return f"{'+' if grade > 0 else '−' if grade < 0 else ''}{abs(grade):.1f}%"


def over(words, gauge):
    """Words over a gauge. Either can be missing."""
    if not (words and gauge):
        return words or gauge
    return Image.alpha_composite(gauge, words)
