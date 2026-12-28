"""What the tool draws itself: photos, cards and words. Colors, fonts and shadows are the ones the maps use."""
import sys
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps

sys.path.insert(0, str(Path(__file__).parent.parent / "maps"))
from drawing import HEADING, LABEL, WHITE, YELLOW, ease, face, write  # noqa: E402

MARGIN = 20  # words stay this far from the sides
COLORS = {"white": WHITE, "yellow": YELLOW}
FONTS = {"heading": HEADING, "label": LABEL}
PHOTO_ZOOM = .055
CARD_ZOOM = .045
PAPER = (250, 250, 248)


class WordsError(Exception):
    """Words that cannot be drawn."""


def open_photo(path):
    with Image.open(path) as image:
        return ImageOps.exif_transpose(image).convert("RGB")


def crop_photo(photo, size, center=.5, middle=.5, show=1, zoomed=0.0):
    """The largest crop with the shape of size, times show. Center and middle are places from 0 to 1."""
    height = min(photo.height, photo.width * size[1] / size[0]) * show * (1 - PHOTO_ZOOM * zoomed)
    width = height * size[0] / size[1]
    left = min(max(center * photo.width - width / 2, 0), photo.width - width)
    top = min(max(middle * photo.height - height / 2, 0), photo.height - height)
    return photo.resize(size, Image.LANCZOS, box=(left, top, left + width, top + height), reducing_gap=3)


def blurred(photo, size):
    """A dark, soft backdrop."""
    small = ImageOps.fit(photo, (480, 480 * size[1] // size[0])).filter(ImageFilter.GaussianBlur(9))
    return small.point(lambda value: int(value * .42)).resize(size, Image.BICUBIC)


@dataclass
class Place:
    """Where a card goes, in picture pixels."""
    area: tuple  # the photo fits inside this before it grows
    center: tuple
    border: float
    shadow: tuple  # right, down, blur


class Card:
    """A whole photo with a white border, over a backdrop. It grows slowly."""

    def __init__(self, photo, backdrop, place):
        self.backdrop, self.center = backdrop.convert("RGBA"), place.center
        # Drawn once, at its largest, twice the size for smooth edges. Each frame only shrinks it a little.
        scale = 2 * min(place.area[0] / photo.width, place.area[1] / photo.height) * (1 + CARD_ZOOM)
        width, height = round(photo.width * scale), round(photo.height * scale)
        border, (right, down, blur) = 2 * place.border, (2 * value for value in place.shadow)
        left, top = round(2 * place.center[0]) - width // 2, round(2 * place.center[1]) - height // 2
        frame = [left - border, top - border, left + width + border, top + height + border]
        shadow = Image.new("RGBA", (2 * backdrop.width, 2 * backdrop.height))
        ImageDraw.Draw(shadow).rectangle([frame[0] + right, frame[1] + down, frame[2] + right, frame[3] + down],
                                         fill=(0, 0, 0, 170))
        layer = shadow.filter(ImageFilter.GaussianBlur(blur))
        ImageDraw.Draw(layer).rectangle(frame, fill=PAPER)
        layer.paste(photo.resize((width, height), Image.LANCZOS), (left, top))
        self.card = layer.reduce(2)

    def draw(self, zoomed):
        step = (1 + CARD_ZOOM) / (1 + CARD_ZOOM * zoomed)
        x, y = (middle * (1 - step) for middle in self.center)
        moved = self.card.transform(self.card.size, Image.AFFINE, (step, 0, x, 0, step, y), Image.BICUBIC)
        picture = self.backdrop.copy()
        picture.alpha_composite(moved)
        return picture.convert("RGB")


def title_words(lines):
    """Each line has text, size and top, and may have color, font and left."""
    words = []
    for line in lines:
        unknown = set(line) - {"text", "size", "top", "color", "font", "left"}
        if unknown:
            raise WordsError(f"title: unknown setting: {', '.join(sorted(unknown))}")
        for key, choices, usual in (("color", COLORS, "white"), ("font", FONTS, "heading")):
            if line.get(key, usual) not in choices:
                raise WordsError(f"title: {line[key]} is not a {key}; use {' or '.join(choices)}")
        words.append((line["text"], FONTS[line.get("font", "heading")], line["size"], line["top"],
                      COLORS[line.get("color", "white")], line.get("left")))
    return words


def lettering(image, words, scale, shadow):
    """Write on a clear picture. Words are text, font, size, top, color and left, or no left for the middle."""
    ready = []
    for text, font, size, top, color, left in words:
        width, length = image.width / scale, face(font, size).getlength(text)
        start = width / 2 - length / 2 if left is None else left
        if start < MARGIN or start + length > width - MARGIN:
            raise WordsError(f'"{text}" is wider than the picture')
        ready.append((text, font, (width / 2, top, size, "ma") if left is None else (left, top, size, "la"), color, 1))
    write(image, ready, scale, shadow)
    return image


def shade(image, color, darkness):
    """Darken a clear picture. Darkness takes a height from 0 to 1 and gives 0 to 1."""
    column = Image.new("L", (1, image.height))
    column.putdata([int(255 * darkness(y / image.height)) for y in range(image.height)])
    image.paste(color, (0, 0, *image.size))
    image.putalpha(column.resize(image.size))


def faded(image, shown):
    image = image.copy()
    image.putalpha(image.getchannel("A").point(lambda value: int(value * shown)))
    return image
