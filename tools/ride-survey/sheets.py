"""Contact sheets: small pictures in order of time, each with a label."""
import subprocess
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageDraw, ImageFont, ImageOps

from ride import SurveyError

FONT = "/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf"
COLUMNS, ROWS = 5, 7
TILE = 400, 225
LABEL = 30
FIRST = 2  # seconds; the start of a clip is often a hand reaching for the camera


def frame_times(clip, every):
    """Every few seconds, and at least one."""
    return list(range(FIRST, int(clip.seconds), every)) or [0]


def grab(clip, second, folder):
    """Save one small frame, unless it is there already."""
    path = folder / f"{clip.name}-{second:04d}.jpg"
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
        return list(pool.map(lambda job: grab(*job, folder), jobs))


def draw(pictures, name, folder):
    """Pictures are a file and its label."""
    folder.mkdir(exist_ok=True)
    for old in folder.glob(f"{name}-*.jpg"):
        old.unlink()
    font, page_size = ImageFont.truetype(FONT, 26), COLUMNS * ROWS
    (width, height), pages = TILE, [pictures[at:at + page_size] for at in range(0, len(pictures), page_size)]
    for number, page in enumerate(pages, 1):
        sheet = Image.new("RGB", (COLUMNS * width, -(-len(page) // COLUMNS) * (height + LABEL)))
        for place, (path, label) in enumerate(page):
            left, top = place % COLUMNS * width, place // COLUMNS * (height + LABEL)
            with Image.open(path) as picture:
                small = ImageOps.contain(ImageOps.exif_transpose(picture).convert("RGB"), (width - 4, height - 2))
            sheet.paste(small, (left + (width - small.width) // 2, top + LABEL))
            ImageDraw.Draw(sheet).text((left + 4, top + 2), label, font=font, fill="white")
        sheet.save(folder / f"{name}-{number}.jpg", quality=82)
    print(f"{name}: {len(pictures)} pictures on {len(pages)} sheets")
