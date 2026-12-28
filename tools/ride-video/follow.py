# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "pillow"]
# ///
"""Follow a rider's red helmet through a clip, so an upright crop can move with them.

usage: follow.py SETTINGS SHOT

SHOT is the id of a shot in the video's settings. Prints a center for it, to paste into the settings, which
are not changed.
"""
import argparse
import json
import sys

import numpy as np

from ride_video import (CLIPS, FRAME_RATE, FRAMES_PER_SECOND, VideoError, clip_time, clock, existing, read_layout,
                        read_settings, read_shots, run_ffmpeg)

WIDTH, HEIGHT = 960, 540  # clips are searched at this size
LOWEST = 380  # red below this is not a helmet
FEWEST = 12  # red pixels
REACH = 50  # how far the helmet can move between frames
CURVE = 4  # the degree of the smooth curve through the places found
ENOUGH = .5  # part of the frames that must show the helmet
EVERY = 6  # frames between the points of the center


def find(frame, last):
    """How far across the helmet is, near where it was last, or nothing."""
    red, green, blue = np.moveaxis(frame[:LOWEST].astype(int), 2, 0)
    _, across = np.nonzero((red > 110) & (red - green > 60) & (red - blue > 45) & (green - blue < 35))
    if last is not None:
        across = across[np.abs(across - last) < REACH]
    if len(across) < FEWEST:
        return None
    # The middle of the reddest strip, so a few red pixels elsewhere do not matter.
    counts = np.histogram(across, bins=WIDTH // 10, range=(0, WIDTH))[0]
    strip = (np.convolve(counts, np.ones(4), "same").argmax() + .5) * 10
    return float(np.median(across[np.abs(across - strip) < 30]))


def smooth(found):
    """A curve through the places that were found, and how far it is from the worst of them."""
    frames = np.array([number for number, place in enumerate(found) if place is not None])
    places = np.array([place for place in found if place is not None])
    curve = np.polynomial.Polynomial.fit(frames, places, CURVE)
    return curve(np.arange(len(found))), float(np.abs(curve(frames) - places).max())


def follow(settings_path, name):
    """The center for a shot, the part of its frames that show the helmet, and the largest miss."""
    folder, settings = read_settings(settings_path)
    song = existing(folder, settings["music"]["file"], "music")
    shots, _ = read_shots(folder, settings, song, read_layout(settings))
    shot = next((shot for shot in shots if shot.settings["id"] == name), None)
    if not shot:
        raise VideoError(f"there is no shot called {name}")
    if shot.kind not in CLIPS:
        raise VideoError(f"{shot.label}: only clips can be followed")

    raw = run_ffmpeg(shot.label, [
        "ffmpeg", "-v", "error", "-hwaccel", "videotoolbox", "-ss", f"{clip_time(shot, 0)[0]:.4f}",
        "-i", str(shot.source), "-an", "-dn", "-vf", f"{clock(shot)},scale={WIDTH}:{HEIGHT}", "-r", FRAME_RATE,
        "-frames:v", str(shot.frames), "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
    found, last = [], None
    for frame in np.frombuffer(raw, "u1").reshape(-1, HEIGHT, WIDTH, 3):
        place = find(frame, last)
        last = last if place is None else place
        found.append(None if place is None else place / WIDTH)
    seen = sum(place is not None for place in found) / max(len(found), 1)
    if seen < ENOUGH:
        raise VideoError(f"{shot.label}: found a red helmet in only {seen:.0%} of the frames")

    curve, miss = smooth(found)
    numbers = [*range(shot.before, len(curve) - 1, EVERY), len(curve) - 1]
    return ([[round((number - shot.before) / FRAMES_PER_SECOND, 3), round(float(curve[number]), 4)]
             for number in numbers], seen, miss)


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("settings")
    parser.add_argument("shot")
    given = parser.parse_args(arguments)
    center, seen, miss = follow(given.settings, given.shot)
    print(f'"center": {json.dumps(center)},')
    print(f"found the helmet in {seen:.0%} of the frames, at most {miss:.1%} of the picture from this path",
          file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except VideoError as error:
        sys.exit(f"error: {error}")
