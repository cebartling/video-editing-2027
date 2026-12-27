"""Save stills and videos, drawing frames on several cores.

`draw` takes seconds and returns a picture. It runs in the pool's workers, so it must be a function
at the top of its file.
"""
import os
import subprocess
from functools import partial

from ground import MapError

FRAMES_PER_SECOND = 24000 / 1001
JOBS = min(10, os.cpu_count())


def draw_still(draw, job):
    seconds, path = job
    draw(seconds).save(path, quality=88)
    return path


def draw_raw(draw, index):
    return draw(index / FRAMES_PER_SECOND).tobytes()


def save_stills(pool, draw, times, folder, name):
    """Times are seconds, separated by commas."""
    try:
        times = [float(time) for time in times.split(",")]
    except ValueError as error:
        raise MapError(f"{times} is not a list of seconds, like 1,8,15") from error
    folder.mkdir(exist_ok=True)
    for path in pool.imap(partial(draw_still, draw), [(time, folder / f"{name}-{time:05.2f}.jpg") for time in times]):
        print(path)


def save_video(pool, draw, seconds, size, scale, out):
    width, height = size
    if width % 2 or height % 2:
        raise MapError(f"a video cannot be {width}x{height}; both must be even")
    frames = round(seconds * FRAMES_PER_SECOND)
    encoder = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
         "-r", "24000/1001", "-i", "-", "-vf", "scale=out_color_matrix=bt709", "-c:v", "hevc_videotoolbox",
         "-b:v", str(int(25_000_000 * scale ** 2)), "-tag:v", "hvc1", "-pix_fmt", "yuv420p", "-colorspace", "bt709",
         "-color_primaries", "bt709", "-color_trc", "bt709", str(out)], stdin=subprocess.PIPE)
    try:
        for raw in pool.imap(partial(draw_raw, draw), range(frames), 4):
            encoder.stdin.write(raw)
        encoder.stdin.close()
    except BrokenPipeError:
        pass  # ffmpeg stopped early; its exit code says so below
    if encoder.wait():
        raise MapError(f"ffmpeg could not write {out}")
    print(f"{out}: {frames} frames")
