"""The shared look: colors, fonts, lines, dots and words.

Lines and dots go on a layer twice the size of the picture, which is then reduced. Positions of
points are in picture pixels. Widths, radii and word positions are for the layout's own size, and
`scale` is how much larger the picture is.
"""
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ORANGE = (255, 98, 28)
WHITE = (255, 255, 255)
YELLOW = (255, 226, 120)
GOLD = (255, 214, 64)
INK = (20, 24, 28)
FONTS = "/System/Library/Fonts/Supplemental/"
HEADING, LABEL = "DIN Condensed Bold.ttf", "DIN Alternate Bold.ttf"


def ease(value):
    value = clamp(value)
    return value * value * (3 - 2 * value)


def clamp(value):
    return min(max(value, 0), 1)


def layer(size):
    return Image.new("RGBA", (size[0] * 2, size[1] * 2))


def stroke(layer, points, color, width, scale):
    width = round(width * 2 * scale)
    points = [(x * 2, y * 2) for x, y in points]
    draw = ImageDraw.Draw(layer)
    draw.line(points, fill=color, width=width, joint="curve")
    for x, y in (points[0], points[-1]):
        draw.ellipse([x - width / 2, y - width / 2, x + width / 2, y + width / 2], fill=color)


def dot(layer, point, radius, color, scale, ring=INK, shown=1):
    x, y = point[0] * 2, point[1] * 2
    for size, fill in ((radius * 1.32, ring), (radius, color)):
        size *= 2 * scale
        ImageDraw.Draw(layer).ellipse([x - size, y - size, x + size, y + size], fill=(*fill, int(255 * shown)))


def face(name, size):
    return ImageFont.truetype(FONTS + name, int(size))


def write(image, words, scale):
    """Words are text, font, (x, y, size, anchor), color and how much they show."""
    shadow, front = (Image.new("RGBA", image.size) for _ in range(2))
    for text, name, (x, y, size, anchor), color, shown in words:
        if shown <= 0:
            continue
        font = face(name, size * scale)
        for sheet, shift, fill in ((shadow, (2, 3), (0, 0, 0, int(235 * shown))),
                                   (front, (0, 0), (*color, int(255 * shown)))):
            ImageDraw.Draw(sheet).text(((x + shift[0]) * scale, (y + shift[1]) * scale), text, font=font, fill=fill,
                                       anchor=anchor)
    image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(4 * scale)))
    image.alpha_composite(front)
