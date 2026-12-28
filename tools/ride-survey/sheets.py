"""Contact sheets: small pictures in order of time, each with a label."""
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFont, ImageOps

from ride import SurveyError

FONT = "/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf"
LABEL = 30
FIRST = 2  # seconds; the start of a clip is often a hand reaching for the camera
PREVIEW = 0, 2.5, 5  # seconds after the moment asked for


@dataclass(frozen=True)
class Layout:
    columns: int
    rows: int
    tile: tuple  # width and height of each picture
    pictures: int = 1  # side by side, under one label


SINGLE, PREVIEWS = Layout(5, 7, (400, 225)), Layout(3, 10, (300, 169), len(PREVIEW))


def frame_times(clip, every):
    """Every few seconds, and at least one."""
    return list(range(FIRST, int(clip.seconds), every)) or [0]


def preview_times(clip, second):
    """The moment, and what follows until the clip ends."""
    return [second] + [second + later for later in PREVIEW[1:] if second + later < clip.seconds - .2]


def grab(clip, second, folder):
    """Save one small frame, unless it is there already."""
    path = folder / f"{clip.name}-{second:04g}.jpg"
    if not path.exists():
        command = ["ffmpeg", "-v", "error", "-y", "-hwaccel", "videotoolbox", "-ss", str(second), "-i",
                   str(clip.path), "-frames:v", "1", "-strict", "unofficial", "-vf", "scale=480:-2", str(path)]
        result = subprocess.run(command, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        if result.returncode or not path.exists():
            raise SurveyError(f"no frame at {second} seconds in {clip.path}: {result.stderr.strip()}")
    return path


def grab_all(jobs, folder):
    folder.mkdir(exist_ok=True)
    # Four at a time: more only fight over the drive and the video decoder.
    with ThreadPoolExecutor(4) as pool:
        made = {(clip.name, second): pool.submit(grab, clip, second, folder)
                for clip, second in {(clip.name, second): (clip, second) for clip, second in jobs}.values()}
        return [made[clip.name, second].result() for clip, second in jobs]


def draw(items, name, folder, layout=SINGLE):
    """Each item is a list of picture files and their label."""
    folder.mkdir(exist_ok=True)
    for old in folder.glob(f"{name}-*.jpg"):
        old.unlink()
    font, columns, page_size = ImageFont.truetype(FONT, 26), layout.columns, layout.columns * layout.rows
    (width, height), pages = layout.tile, [items[at:at + page_size] for at in range(0, len(items), page_size)]
    across = width * layout.pictures
    for number, page in enumerate(pages, 1):
        sheet = Image.new("RGB", (columns * across, -(-len(page) // columns) * (height + LABEL)))
        for place, (paths, label) in enumerate(page):
            left, top = place % columns * across, place // columns * (height + LABEL)
            for number_across, path in enumerate(paths):
                with Image.open(path) as picture:
                    small = ImageOps.contain(ImageOps.exif_transpose(picture).convert("RGB"), (width - 4, height - 2))
                sheet.paste(small, (left + number_across * width + (width - small.width) // 2, top + LABEL))
            ImageDraw.Draw(sheet).text((left + 4, top + 2), label, font=font, fill="white")
        sheet.save(folder / f"{name}-{number}.jpg", quality=82)
    print(f"{name}: {len(items)} on {len(pages)} sheets")
