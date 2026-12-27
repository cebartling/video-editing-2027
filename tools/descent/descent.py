# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "pillow", "rasterio"]
# ///
"""Draw a 3D view of a steep descent, with the camera following the riders down.

usage: descent.py fetch SETTINGS
       descent.py still SETTINGS 1,8,15 [--tall] [--width N]
       descent.py video SETTINGS OUT.mp4 [--tall] [--width N]
       descent.py check SETTINGS [--tall]

SETTINGS is a JSON file kept with the ride. fetch downloads the ground into ground.npz beside it,
and stills go into stills/ beside it.
"""
import argparse
import dataclasses
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import ground
from ground import FAR_CELL, DescentError, Ground, blur, sample, shade
from track import Track, read_gpx

FRAMES_PER_SECOND = 24000 / 1001
JOBS = 10
FOCAL = 1750  # for a picture of the layout's own size
SANDSTONE = ((168, 142, 108), (158, 96, 66))
FARTHEST = 19000  # meters
MARGIN = timedelta(minutes=5)  # track shown before and after the descent

ORANGE = (255, 98, 28)
WHITE = (255, 255, 255)
YELLOW = (255, 226, 120)
GOLD = (255, 214, 64)
INK = (20, 24, 28)
FONTS = "/System/Library/Fonts/Supplemental/"
HEADING, LABEL = "DIN Condensed Bold.ttf", "DIN Alternate Bold.ttf"
CREDIT = "Elevation: U.S. Geological Survey"


def ease(value):
    value = clamp(value)
    return value * value * (3 - 2 * value)


def clamp(value):
    return min(max(value, 0), 1)


@dataclasses.dataclass(frozen=True)
class Layout:
    """Times are seconds, distances are meters, angles are degrees, and text is x, y, size, anchor."""
    size: tuple
    seconds: float
    clock: tuple  # when the dot leaves the top and reaches the bottom
    move_in: tuple  # start and length
    pull_back: tuple
    close: float
    far: float
    close_angle: float
    far_angle: float
    turn: tuple
    follow: tuple  # how far ahead and behind the dot's place is averaged, and how sharply
    lean: float  # how much the wide view looks at the middle of the descent, not the dot
    aim_above: float  # moves the dot down in a tall frame
    lines: tuple  # faint line, white edge, orange
    dots: tuple  # top, bottom, riders
    text_in: tuple
    title: tuple
    height: tuple
    time: tuple
    credit: tuple
    name_ends: bool


LAYOUTS = {
    "wide": Layout(
        size=(1920, 1080), seconds=24, clock=(1.6, 21.6), move_in=(.6, 4.2), pull_back=(18.6, 4.6),
        close=720, far=2050, close_angle=24, far_angle=16, turn=(-24, 16), follow=(3.6, 1.4), lean=.85, aim_above=0,
        lines=(3.2, 8, 5.4), dots=(8, 9, 10), text_in=(.5, .7), title=(70, 60, 76, "la"),
        height=(70, 1030, 104, "ls"), time=(1850, 1030, 104, "rs"), credit=(1895, 1066, 15, "rd"), name_ends=True),
    "tall": Layout(
        size=(1080, 1920), seconds=13, clock=(.9, 11.4), move_in=(.3, 2.6), pull_back=(9.6, 2.8),
        close=800, far=2150, close_angle=25, far_angle=19, turn=(-20, 14), follow=(2, .8), lean=1, aim_above=330,
        lines=(4.5, 12, 8), dots=(12, 13, 14), text_in=(.2, .5), title=(540, 235, 150, "ma"),
        height=(70, 1490, 140, "ls"), time=(1010, 1490, 140, "rs"), credit=(90, 1563, 20, "la"), name_ends=False),
}


def wide_darkness(part):
    return 175 * ease((part - .8) / .2)


def tall_darkness(part):
    behind_numbers = ease((part - .67) / .08) * (1 - .35 * clamp((part - .82) / .18))
    return 150 * max(behind_numbers, .7 * ease((.22 - part) / .2))


class Settings:
    def __init__(self, path):
        self.path = Path(path)
        try:
            values = json.loads(self.path.read_text())
            self.title, self.lidar = values["title"], values["lidar"]
            self.project, self.zone, self.size = (self.lidar[key] for key in ("project", "zone", "size"))
            self.track = self.path.parent / values["track"]
            self.start, self.end = (read_time(values[key]) for key in ("start", "end"))
        except OSError as error:
            raise DescentError(f"cannot read {path}: {error.strerror}") from error
        except json.JSONDecodeError as error:
            raise DescentError(f"{path} is not JSON: {error}") from error
        except KeyError as error:
            raise DescentError(f"{path} has no {error} setting") from error
        self.show = ([read_time(value) for value in values["show"]] if "show" in values
                     else [self.start - MARGIN, self.end + MARGIN])
        self.colors = values.get("colors", SANDSTONE)
        self.camera = values.get("camera", {})
        self.ground = self.path.parent / "ground.npz"

    def layout(self, name):
        changes = self.camera.get(name, {})
        unknown = changes.keys() - {field.name for field in dataclasses.fields(Layout)}
        if unknown:
            raise DescentError(f"unknown camera settings: {', '.join(sorted(unknown))}")
        return dataclasses.replace(LAYOUTS[name], **changes)

    def read_track(self):
        """Times, and meters east and north in the UTM zone, for the part of the track to show."""
        from rasterio.warp import transform

        times, lats, lons = read_gpx(self.track)
        shown = (times >= self.show[0].timestamp()) & (times <= self.show[1].timestamp())
        if shown.sum() < 2:
            raise DescentError("the descent's times are outside the track")
        x, y = transform("EPSG:4326", f"EPSG:{26900 + self.zone}", lons[shown].tolist(), lats[shown].tolist())
        return times[shown], np.array(x), np.array(y)


def read_time(text):
    try:
        time = datetime.fromisoformat(text)
    except ValueError as error:
        raise DescentError(f"{text} is not a time") from error
    if time.tzinfo is None:
        raise DescentError(f"{text} needs a time zone, like {text}-06:00")
    return time


def fetch(settings):
    _, x, y = settings.read_track()
    middle = (x.min() + x.max()) / 2, (y.min() + y.max()) / 2
    ground.fetch(middle, settings.size, settings.project, settings.zone).save(settings.ground)


@dataclasses.dataclass(frozen=True)
class Camera:
    """It never tilts. The horizon moves instead, so upright things stay upright."""
    target: np.ndarray
    position: np.ndarray
    distance: float
    forward: np.ndarray
    right: np.ndarray
    horizon: float
    focal: float
    width: int

    def project(self, x, y, z):
        """Where places appear in the picture, and how far away they are."""
        east, south = x - self.position[0], y - self.position[1]
        distance = np.maximum(east * self.forward[0] + south * self.forward[1], 30)
        across = east * self.right[0] + south * self.right[1]
        return np.c_[self.width / 2 + self.focal * across / distance,
                     self.horizon + self.focal * (self.position[2] - z) / distance], distance


class Descent:
    """Each frame depends only on its time."""

    def __init__(self, settings_path, layout="wide", width=None):
        settings = Settings(settings_path)
        self.layout = settings.layout(layout)
        self.darkness = {"wide": wide_darkness, "tall": tall_darkness}[layout]
        self.width = width or self.layout.size[0]
        self.scale = self.width / self.layout.size[0]
        self.size = (self.width, self.width * self.layout.size[1] // self.layout.size[0])
        self.title, self.start, self.end = settings.title, settings.start, settings.end

        self.ground = Ground.load(settings.ground)
        self.ground.near = blur(self.ground.near, 1)
        lowest, highest = float(self.ground.near.min()), float(self.ground.near.max())
        self.colors, self.soft_colors, self.far_colors = (
            shade(heights, cell, lowest, highest, settings.colors)
            for heights, cell in ((self.ground.near, 1), (blur(self.ground.near, 3), 1), (self.ground.far, FAR_CELL)))

        times, x, y = settings.read_track()
        self.track = Track(x - self.ground.corner[0], self.ground.corner[1] - y, times, self.ground.height,
                           self.start.timestamp(), self.end.timestamp())
        top, bottom = self.track.place(self.track.top), self.track.place(self.track.bottom)
        self.downhill = np.arctan2(bottom[1] - top[1], bottom[0] - top[0])
        self.middle = self.track.place((self.track.top + self.track.bottom) / 2)
        self.middle[2] = (top[2] + bottom[2]) / 2

    def part(self, seconds):
        first, last = self.layout.clock
        return clamp((seconds - first) / (last - first))

    def reached(self, seconds):
        return self.track.at(self.part(seconds))

    def time_of_day(self, seconds):
        time = self.start + (self.end - self.start) * self.part(seconds)
        return f"{time.hour % 12 or 12}:{time.minute:02d} {'am' if time.hour < 12 else 'pm'}"

    def camera(self, seconds):
        layout = self.layout
        reach, spread = layout.follow
        around = np.linspace(-reach, reach, 37)
        target = np.average([self.track.place(self.reached(seconds + shift)) for shift in around], 0,
                            np.exp(-.5 * (around / spread) ** 2))
        away = max(1 - ease((seconds - layout.move_in[0]) / layout.move_in[1]),
                   ease((seconds - layout.pull_back[0]) / layout.pull_back[1]))
        lean = away * layout.lean
        target = target * (1 - lean) + self.middle * lean
        distance = np.exp(np.log(layout.close) * (1 - away) + np.log(layout.far) * away)
        target[2] += distance * layout.aim_above / FOCAL
        angle = np.tan(np.radians(layout.close_angle + (layout.far_angle - layout.close_angle) * away))
        turned = layout.turn[0] + (layout.turn[1] - layout.turn[0]) * seconds / layout.seconds
        direction = self.downhill + np.radians(turned)

        forward = -np.array([np.cos(direction), np.sin(direction)])
        focal = FOCAL * self.scale
        return Camera(target, np.r_[target[:2] - distance * forward, target[2] + distance * angle], distance, forward,
                      np.array([-forward[1], forward[0]]), (460 - 30 * away) * self.scale - focal * angle, focal,
                      self.width)

    def landscape(self, camera):
        """The ground and sky, and the distance of every pixel."""
        width, height = self.size
        steps = int(1500 * max(1, self.scale * .8))
        distances = np.geomspace(camera.distance * .18, FARTHEST, steps)[:, None]
        across = (np.arange(width) - width / 2 + .5) / camera.focal

        def places(distance):
            return (camera.position[axis] + distance * (camera.forward[axis] + camera.right[axis] * across)
                    for axis in (0, 1))

        rows = camera.horizon + camera.focal * (camera.position[2] - self.ground.height(*places(distances))) / distances
        highest = np.minimum.accumulate(rows, 0)
        depth = first_ground(rows, highest, distances[:, 0], height)

        sky = np.isinf(depth)
        near_depth = np.where(sky, 1, depth)
        x, y = places(near_depth)
        weight, far_x, far_y = self.ground.split(x, y)
        weight = weight[..., None]
        # Fine detail shimmers when a pixel covers much of it, so distant ground uses the blurred colors.
        soft = np.clip((near_depth / camera.focal - .6) / .8, 0, 1)[..., None].astype("f4")
        picture = ((sample(self.colors, x, y) * (1 - soft) + sample(self.soft_colors, x, y) * soft) * weight
                   + sample(self.far_colors, far_x, far_y) * (1 - weight))
        haze = (1 - np.exp(-np.maximum(near_depth - 1500, 0) / 15000))[..., None]
        picture = picture * (1 - haze) + np.array([176, 196, 210.]) * haze
        down = np.linspace(0, 1, height)[:, None, None]
        picture = np.where(sky[..., None], np.array([98, 136, 178.]) * (1 - down) + np.array([200, 212, 218.]) * down,
                           picture)
        return Image.fromarray(np.clip(picture, 0, 255).astype("u1")).convert("RGBA"), depth

    def frame(self, seconds):
        layout, track = self.layout, self.track
        camera = self.camera(seconds)
        image, _ = self.landscape(camera)
        reached = self.reached(seconds)
        shown = ease((seconds - layout.text_in[0]) / layout.text_in[1])

        def line(first, last):
            return camera.project(*track.piece(first, last))[0]

        def spot(distance):
            return camera.project(*(np.array([value]) for value in track.place(distance)))[0][0]

        faint, edge, orange = layout.lines
        layer = self._layer()
        self._stroke(layer, line(track.distances[0], track.distances[-1]), WHITE, faint)
        layer = layer.reduce(2)
        layer.putalpha(layer.getchannel("A").point(lambda value: int(value * .5)))
        image.alpha_composite(layer)

        layer = self._layer()
        if reached > track.top + 3:
            points = line(track.top, reached)
            self._stroke(layer, points, WHITE, edge)
            self._stroke(layer, points, ORANGE, orange)
        top, bottom = spot(track.top), spot(track.bottom)
        for point, radius, color, ring in zip((top, bottom, spot(reached)), layout.dots, (WHITE, GOLD, ORANGE),
                                              (INK, INK, WHITE)):
            self._disc(layer, point, radius * 1.32, ring)
            self._disc(layer, point, radius, color)
        image.alpha_composite(layer.reduce(2))

        self._darken(image, shown)
        feet = round(track.feet(reached), -1)
        words = [(self.title, HEADING, layout.title, WHITE, shown), (f"{feet:,.0f} ft", HEADING, layout.height, WHITE, shown),
                 (self.time_of_day(seconds), HEADING, layout.time, YELLOW, shown),
                 (CREDIT, LABEL, layout.credit, (225, 225, 225), .75 * shown)]
        if layout.name_ends:
            for point, name, color in ((top, "TOP", WHITE), (bottom, "BOTTOM", YELLOW)):
                x, y = point / self.scale
                inside = clamp((y - 130) / 40) * clamp((900 - y) / 30) * clamp((1800 - x) / 60)
                words.append((name, LABEL, (x + 24, y, 26, "lm"), color, shown * inside))
        self._write(image, words)
        return image.convert("RGB")

    def movement(self):
        """How far the camera and the dot move from frame to frame, in meters."""
        times = np.arange(round(self.layout.seconds * FRAMES_PER_SECOND)) / FRAMES_PER_SECOND
        camera = moves([self.camera(time).position for time in times])
        dot = moves([self.track.place(self.reached(time)) for time in times])
        running = (times[:-1] >= self.layout.clock[0]) & (times[1:] <= self.layout.clock[1])
        return {"camera_jerk": float(np.abs(np.diff(camera)).max()), "dot_most": float(dot.max()),
                "dot_usual": float(np.median(dot[running])), "frozen": int((dot[running] < .01).sum())}

    def _layer(self):
        """Lines and dots are drawn at twice the size, then reduced."""
        return Image.new("RGBA", (self.size[0] * 2, self.size[1] * 2))

    def _stroke(self, layer, points, color, width):
        width = round(width * 2 * self.scale)
        points = [tuple(point) for point in points * 2]
        draw = ImageDraw.Draw(layer)
        draw.line(points, fill=color, width=width, joint="curve")
        for x, y in (points[0], points[-1]):
            draw.ellipse([x - width / 2, y - width / 2, x + width / 2, y + width / 2], fill=color)

    def _disc(self, layer, point, radius, color):
        (x, y), radius = point * 2, radius * 2 * self.scale
        ImageDraw.Draw(layer).ellipse([x - radius, y - radius, x + radius, y + radius], fill=color)

    def _darken(self, image, shown):
        height = image.height
        mask = Image.new("L", (1, height))
        mask.putdata([int(self.darkness(y / height) * shown) for y in range(height)])
        image.paste(Image.new("RGBA", image.size, (12, 17, 18, 255)), (0, 0), mask.resize(image.size))

    def _write(self, image, words):
        shadow, front = (Image.new("RGBA", image.size) for _ in range(2))
        for text, face, (x, y, size, anchor), color, shown in words:
            if shown <= 0:
                continue
            font = ImageFont.truetype(FONTS + face, int(size * self.scale))
            for layer, shift, fill in ((shadow, (2, 3), (0, 0, 0, int(235 * shown))),
                                       (front, (0, 0), (*color, int(255 * shown)))):
                ImageDraw.Draw(layer).text(((x + shift[0]) * self.scale, (y + shift[1]) * self.scale), text, font=font,
                                           fill=fill, anchor=anchor)
        image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(4 * self.scale)))
        image.alpha_composite(front)


def moves(places):
    return np.linalg.norm(np.diff(places, axis=0), axis=1)


def first_ground(rows, highest, distances, height):
    """For every pixel, the distance of the first ground that reaches it. Sky is infinite."""
    wanted = np.arange(height) + .5
    last = len(distances) - 1
    depth = np.full((height, rows.shape[1]), np.inf)
    for column in range(rows.shape[1]):
        step = np.searchsorted(-highest[:, column], -wanted)
        found = step <= last
        step = np.clip(step, 1, last)
        above, before, after = highest[step - 1, column], rows[step - 1, column], rows[step, column]
        # Between two steps on open ground, the distance lies between theirs. Behind a ridge, use the farther one.
        open_ground = (before <= above + 1e-6) & (before > after)
        part = np.where(open_ground, np.clip((before - wanted) / np.maximum(before - after, 1e-6), 0, 1), 1)
        depth[found, column] = (distances[step - 1] * (1 - part) + distances[step] * part)[found]
    return depth


def start_worker(*settings):
    global worker
    worker = Descent(*settings)


def draw_still(job):
    seconds, path = job
    worker.frame(seconds).save(path, quality=88)
    return path


def draw_raw(index):
    return worker.frame(index / FRAMES_PER_SECOND).tobytes()


def save_stills(pool, times, folder, layout):
    folder.mkdir(exist_ok=True)
    for path in pool.imap(draw_still, [(time, folder / f"{layout}-{time:05.2f}.jpg") for time in times]):
        print(path)


def save_video(pool, view, out):
    width, height = view.size
    if width % 2 or height % 2:
        raise DescentError(f"a video cannot be {width}x{height}; both must be even")
    frames = round(view.layout.seconds * FRAMES_PER_SECOND)
    encoder = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
         "-r", "24000/1001", "-i", "-", "-vf", "scale=out_color_matrix=bt709", "-c:v", "hevc_videotoolbox",
         "-b:v", str(int(25_000_000 * view.scale ** 2)), "-tag:v", "hvc1", "-pix_fmt", "yuv420p", "-colorspace", "bt709",
         "-color_primaries", "bt709", "-color_trc", "bt709", str(out)], stdin=subprocess.PIPE)
    try:
        for raw in pool.imap(draw_raw, range(frames), 4):
            encoder.stdin.write(raw)
        encoder.stdin.close()
    except BrokenPipeError:
        pass  # ffmpeg stopped early; its exit code says so below
    if encoder.wait():
        raise DescentError(f"ffmpeg could not write {out}")
    print(f"{out}: {frames} frames")


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Draw a 3D view of a steep descent.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, extra in (("fetch", None), ("still", "times"), ("video", "out"), ("check", None)):
        command = commands.add_parser(name)
        command.add_argument("settings", type=Path)
        if extra:
            command.add_argument(extra)
        if name != "fetch":
            command.add_argument("--tall", action="store_const", const="tall", default="wide", dest="layout")
        if name in ("still", "video"):
            command.add_argument("--width", type=int)
    options = parser.parse_args(arguments)

    try:
        if options.command == "fetch":
            fetch(Settings(options.settings))
            print("saved the ground")
            return 0
        view = Descent(options.settings, options.layout, getattr(options, "width", None))
        if options.command == "check":
            print("{dot_usual:.1f} m a frame for the dot, {dot_most:.1f} at most, still for {frozen} frames; "
                  "camera jerk {camera_jerk:.2f}".format(**view.movement()))
            return 0
        jobs = min(JOBS, os.cpu_count())
        with Pool(jobs, start_worker, (options.settings, options.layout, options.width)) as pool:
            if options.command == "still":
                times = [float(time) for time in options.times.split(",")]
                save_stills(pool, times, options.settings.parent / "stills", options.layout)
            else:
                save_video(pool, view, options.out)
    except DescentError as error:
        print(f"descent: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
