"""The two shapes of video. Each has its own sizes, places for words, fades and file format."""
from PIL import Image, ImageDraw

from pictures import Place, WordsError, lettering, shade, title_words
from drawing import HEADING, LABEL, ORANGE, SOFT, STRONG, WHITE, YELLOW, clamp, ease, face  # found by way of pictures


class LayoutError(Exception):
    """A layout or width that does not exist."""


class Tall:
    """Upright, for Reels."""
    name = "tall"
    widths = (1080,)
    shape = 9, 16
    photo_show = 1
    fade_in, fade_out = 0, 1.2
    sheet, sheet_columns = (225, 400), 12
    styles = ("plain", "quote", "heading")
    shadow = STRONG
    pixels = "yuv420p"
    encoder = ["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-maxrate", "25M", "-bufsize", "50M",
               "-profile:v", "high"]

    def __init__(self, width=None):
        width = width or self.widths[0]
        if width not in self.widths:
            raise LayoutError(f"a {self.name} video is {' or '.join(map(str, self.widths))} wide, not {width}")
        self.size = width, width * self.shape[1] // self.shape[0]
        self.scale = width / self.widths[0]

    def times(self, kind, titled, first):
        """When words appear, for how long, and how long before the end they leave, and for how long."""
        return (.05, .3, .6, .3) if titled else (.35, .4, .7, .4)

    def title(self, lines):
        return lettering(Image.new("RGBA", self.size), title_words(lines), self.scale, self.shadow)

    def caption(self, kind, text, style="plain", top=None):
        """Plain is near the top. Quote is lower, over a darkened bottom. Heading has a large yellow first line."""
        self.check(style)
        lines, image = text.split("\n"), Image.new("RGBA", self.size)
        top = top if top is not None else 1040 if style == "quote" else 235
        if style == "heading":
            words = [(lines[0], HEADING, 170, top, YELLOW, None)]
            words += [(line, LABEL, 74, top + 177 + 90 * number, WHITE, None) for number, line in enumerate(lines[1:])]
        else:
            size = 112 if style == "quote" or len(lines) > 1 else 120
            words = [(line, HEADING, size, top + 116 * number, WHITE, None) for number, line in enumerate(lines)]
        if style == "quote":
            shade(image, (12, 14, 16), lambda y: 165 / 255 * ease((y * self.size[1] - top + 190) / 250))
        return lettering(image, words, self.scale, self.shadow)

    def check(self, style):
        if style not in self.styles:
            raise WordsError(f"{style} is not a caption style; use {', '.join(self.styles)}")

    def card(self, photo, captioned):
        return Place((980, 1060), (540, 1010 if captioned else 930), 12, (8, 14, 18))


class Wide(Tall):
    """Widescreen, for YouTube: a 1080p preview, or 4K."""
    name = "wide"
    widths = (1920, 3840)
    shape = 16, 9
    photo_show = .97
    fade_in, fade_out = .8, 1.5
    sheet, sheet_columns = (320, 180), 9
    styles = ("plain", "shaded")
    shadow = SOFT
    pixels = "p010le"

    @property
    def encoder(self):
        return ["-c:v", "hevc_videotoolbox", "-profile:v", "main10", "-b:v", "25M" if self.scale == 1 else "90M",
                "-tag:v", "hvc1", "-bsf:v",
                "hevc_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1"]

    def times(self, kind, titled, first):
        if titled:
            return 1.3 if first else .35, .5, .9, .5  # the first shot has to come out of black
        return (.7, .7, .7, .5) if kind == "card" else (.5, .5, .9, .5)

    def title(self, lines):
        """A first line on the left gets an orange line under it, as wide as its words."""
        image = super().title(lines)
        if len(lines) > 1 and "left" in lines[0]:
            text, font, size, _, _, left = title_words(lines)[0]
            height = (lines[1]["top"] - 15) * self.scale
            ImageDraw.Draw(image).line([(left * self.scale, height),
                                        ((left + face(font, size).getlength(text)) * self.scale, height)],
                                       fill=ORANGE, width=int(4 * self.scale))
        return image

    def caption(self, kind, text, style="plain", top=None):
        """At the top left, or beside a card. Shaded darkens the top of the picture."""
        self.check(style)
        lines, image = text.split("\n"), Image.new("RGBA", self.size)
        left, size, step, start = 70, 76, 85, 60
        if kind == "card":
            left, size, step = 110, 100, 112
            start = 540 - step * len(lines) / 2 + 6  # in the middle, by eye
        start = top if top is not None else start
        if style == "shaded":
            shade(image, (8, 14, 16), lambda y: 2 / 3 * clamp((14 / 54 - y) * 54 / 14))
        return lettering(image, [(line, HEADING, size, start + step * number, WHITE, left)
                                 for number, line in enumerate(lines)], self.scale, self.shadow)

    def card(self, photo, captioned):
        area = 1067 if captioned else 1700, 900 if photo.height > photo.width else 800
        return Place(*(tuple(value * self.scale for value in pair)
                       for pair in (area, (1330 if captioned else 960, 540))),
                     9 * self.scale, tuple(value * self.scale for value in (6, 12, 16)))


def layout(name, width=None):
    kinds = {kind.name: kind for kind in (Tall, Wide)}
    if name not in kinds:
        raise LayoutError(f"{name} is not a layout; use {' or '.join(kinds)}")
    return kinds[name](width)
