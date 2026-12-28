"""What the tool draws itself: photos, cards and words. Colors, fonts and shadows are the ones the maps use."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps

sys.path.insert(0, str(Path(__file__).parent.parent / "maps"))
from drawing import HEADING, LABEL, STRONG, WHITE, YELLOW, ease, face, write  # noqa: E402

SIZE = WIDTH, HEIGHT = 1080, 1920
MARGIN = 20  # words stay this far from the sides
COLORS = {"white": WHITE, "yellow": YELLOW}
FONTS = {"heading": HEADING, "label": LABEL}
STYLES = ("plain", "quote", "heading")
PHOTO_ZOOM = .055
CARD_ZOOM = .045
CARD_AREA = 980, 1060
CARD_BORDER = 12
PAPER = (250, 250, 248)


class WordsError(Exception):
    """Words that cannot be drawn."""


def open_photo(path):
    with Image.open(path) as image:
        return ImageOps.exif_transpose(image).convert("RGB")


def crop_photo(photo, center, zoomed=0.0):
    """A full-height upright slice around center, which is 0 at the left edge and 1 at the right."""
    height = min(photo.height, photo.width * HEIGHT / WIDTH) * (1 - PHOTO_ZOOM * zoomed)
    width = height * WIDTH / HEIGHT
    left = min(max(center * photo.width - width / 2, 0), photo.width - width)
    top = (photo.height - height) / 2
    return photo.resize(SIZE, Image.LANCZOS, box=(left, top, left + width, top + height), reducing_gap=3)


class Card:
    """A whole photo with a white border, over a backdrop. It grows slowly."""

    def __init__(self, photo, backdrop, backdrop_center, words):
        self.backdrop = crop_photo(backdrop, backdrop_center).convert("RGBA")
        self.middle = 1010 if words else 930
        # Drawn once, at its largest, twice the size for smooth edges. Each frame only shrinks it a little.
        scale = 2 * min(CARD_AREA[0] / photo.width, CARD_AREA[1] / photo.height) * (1 + CARD_ZOOM)
        width, height = round(photo.width * scale), round(photo.height * scale)
        border = 2 * CARD_BORDER
        left, top = WIDTH - width // 2, 2 * self.middle - height // 2
        frame = [left - border, top - border, left + width + border, top + height + border]
        shadow = Image.new("RGBA", (2 * WIDTH, 2 * HEIGHT))
        ImageDraw.Draw(shadow).rectangle([frame[0] + 16, frame[1] + 28, frame[2] + 16, frame[3] + 28],
                                         fill=(0, 0, 0, 170))
        layer = shadow.filter(ImageFilter.GaussianBlur(36))
        ImageDraw.Draw(layer).rectangle(frame, fill=PAPER)
        layer.paste(photo.resize((width, height), Image.LANCZOS), (left, top))
        self.card = layer.reduce(2)

    def draw(self, zoomed):
        step = (1 + CARD_ZOOM) / (1 + CARD_ZOOM * zoomed)
        x, y = WIDTH / 2 * (1 - step), self.middle * (1 - step)
        moved = self.card.transform(SIZE, Image.AFFINE, (step, 0, x, 0, step, y), Image.BICUBIC)
        picture = self.backdrop.copy()
        picture.alpha_composite(moved)
        return picture.convert("RGB")


def title(lines):
    """A clear picture with the title. Each line has text, size and top, and may have color, font and left."""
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
    return lettering(words)


def caption(text, style="plain", top=None):
    """A clear picture with a caption. Lines are separated by a line break.

    plain is large, near the top. quote is lower, over a darkened bottom. heading has a large yellow first line.
    """
    if style not in STYLES:
        raise WordsError(f"{style} is not a caption style; use {', '.join(STYLES)}")
    lines = text.split("\n")
    top = top if top is not None else 1040 if style == "quote" else 235
    if style == "heading":
        words = [(lines[0], HEADING, 170, top, YELLOW, None)]
        words += [(line, LABEL, 74, top + 177 + 90 * number, WHITE, None) for number, line in enumerate(lines[1:])]
        return lettering(words)
    size = 112 if style == "quote" or len(lines) > 1 else 120
    words = [(line, HEADING, size, top + 116 * number, WHITE, None) for number, line in enumerate(lines)]
    return lettering(words, darken_from=top - 190 if style == "quote" else None)


def lettering(words, darken_from=None):
    image = Image.new("RGBA", SIZE)
    if darken_from is not None:
        shade = Image.new("L", (1, HEIGHT))
        shade.putdata([int(165 * ease((y - darken_from) / 250)) for y in range(HEIGHT)])
        image.paste((12, 14, 16), (0, 0, *SIZE))
        image.putalpha(shade.resize(SIZE))
    ready = []
    for text, font, size, top, color, left in words:
        start = WIDTH / 2 - face(font, size).getlength(text) / 2 if left is None else left
        if start < MARGIN or start + face(font, size).getlength(text) > WIDTH - MARGIN:
            raise WordsError(f'"{text}" is wider than the picture')
        ready.append((text, font, (WIDTH / 2, top, size, "ma") if left is None else (left, top, size, "la"), color, 1))
    write(image, ready, 1, STRONG)
    return image


def faded(image, shown):
    image = image.copy()
    image.putalpha(image.getchannel("A").point(lambda value: int(value * shown)))
    return image
