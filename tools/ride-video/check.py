# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow"]
# ///
"""Look for faults in a finished video: black, clips that stand still, or a wrong length. Prints the loudness.

usage: check.py SETTINGS VIDEO [PREVIEW]

With a preview, also checks that the video looks and sounds the same as it.
"""
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ride_video import (CLIPS, FRAMES_PER_SECOND, VideoError, count_frames, existing, read_layout, read_settings,
                        read_shots)

BLACK, STILL = "blackdetect=d=0.2:pix_th=0.05", "freezedetect=n=0.002:d=0.4"
ALIKE = .9  # how much a 4K frame must look like the preview's, where 1 is the same
EVERY = 6  # frames between comparisons


def report(*command):
    """What ffmpeg says on its way through a video."""
    result = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *command, "-f", "null", "-"],
                            capture_output=True, text=True)
    if result.returncode:
        raise VideoError(f"ffmpeg failed: {result.stderr.strip()[-500:]}")
    return result.stdout + result.stderr


def check_video(settings_path, video, preview=None):
    """Print the loudness and return the problems found."""
    folder, settings = read_settings(settings_path)
    song = existing(folder, settings["music"]["file"], "music")
    layout = read_layout(settings)
    shots, frames = read_shots(folder, settings, song, layout)
    end = frames[-1] / FRAMES_PER_SECOND
    with ThreadPoolExecutor() as pool:
        look = pool.submit(report, "-hwaccel", "videotoolbox", "-i", str(video), "-an", "-vf",
                           f"scale=320:-2,{BLACK},{STILL}")
        sound = pool.submit(report, "-i", str(video), "-vn", "-af", "ebur128=peak=true:framelog=quiet")
        different = pool.submit(differences, video, preview) if preview else None
        look, sound = look.result(), sound.result()
        problems = different.result() if different else []

    print(", ".join(re.findall(r"I:\s+(\S+ LUFS)", sound)[-1:] + re.findall(r"Peak:\s+(\S+ dBFS)", sound)[-1:]))
    made = count_frames(video)
    if made != frames[-1]:
        problems.append(f"the video has {made} frames, not {frames[-1]}")
    for start, stop in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", look):
        if float(stop) > layout.fade_in and float(start) < end - layout.fade_out:
            problems.append(f"black at {float(start):.1f} seconds")
    for start in map(float, re.findall(r"freeze_start: ([\d.]+)", look)):
        shot = next((shot for shot, last in zip(shots, frames[1:])
                     if round(start * FRAMES_PER_SECOND) + 1 < last), shots[-1])
        if shot.kind in CLIPS:
            problems.append(f"{shot.label} stands still at {start:.1f} seconds")
    return problems


def differences(video, preview):
    """Where the final and the preview do not look or sound the same."""
    problems = []
    with ThreadPoolExecutor() as pool:
        sums = list(pool.map(sound_sum, (video, preview)))
    if sums[0] != sums[1]:
        problems.append("the sound is not the same as the preview's")
    small = f"select='not(mod(n,{EVERY}))',scale=480:-2,format=yuv420p"
    compared = report("-hwaccel", "videotoolbox", "-i", str(video), "-hwaccel", "videotoolbox", "-i", str(preview),
                      "-an", "-filter_complex", f"[0:v]{small}[a];[1:v]{small}[b];[a][b]ssim=stats_file=-", "-fps_mode",
                      "passthrough")
    alike, frame = min((float(value), int(number) - 1) for number, value in
                       re.findall(r"^n:(\d+) .*All:([\d.]+)", compared, re.MULTILINE))
    print(f"least like the preview: {alike:.3f} at {frame * EVERY / FRAMES_PER_SECOND:.1f} seconds")
    if alike < ALIKE:
        problems.append(f"looks different from the preview at {frame * EVERY / FRAMES_PER_SECOND:.1f} seconds")
    return problems


def sound_sum(video):
    """The same for two videos only if their sound is."""
    command = ["ffmpeg", "-v", "error", "-i", str(video), "-vn", "-c", "copy", "-f", "md5", "-"]
    return subprocess.run(command, capture_output=True, check=True).stdout


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    try:
        found = check_video(sys.argv[1], *map(Path, sys.argv[2:]))
    except VideoError as error:
        sys.exit(f"error: {error}")
    print("\n".join(found) or "no problems found")
    sys.exit(bool(found))
