# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow"]
# ///
"""Make the small video files that storyboard-viewer plays.

usage: storyboard_prep.py PLAN OUT

PLAN is a JSON shot list; source paths in it are relative to PLAN. Every choice for a shot
becomes a video of the shot's exact length, photos included, plus a few extra frames at each
end that meets another shot, for the dissolve. Rough maps are drawn from GPX files. OUT gets storyboard.json and media/. Files whose
settings have not changed are kept. Sources are only read.
"""
import hashlib
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

import rough_map

FRAME_RATE = "24000/1001"
FRAMES_PER_SECOND = 24000 / 1001
# Extra frames on each side of a cut, so a dissolve lasts twice this long.
HANDLE = 6
PHOTO_TYPES = {".jpg", ".jpeg", ".png"}
FIT = "scale=960:540:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=960:540:-1:-1,setsar=1"
FILL = "scale=960:540:force_original_aspect_ratio=increase:force_divisible_by=2,crop=960:540,setsar=1"


class PrepError(Exception):
    """A problem with the plan or its sources."""


def prepare(plan_path, out):
    """Write the storyboard folder and return how many clips were made."""
    plan_path, out = Path(plan_path), Path(out)
    plan = json.loads(plan_path.read_text())
    media = out / "media"
    media.mkdir(parents=True, exist_ok=True)

    jobs, shots = {}, []
    last = len(plan["shots"]) - 1
    for index, shot in enumerate(plan["shots"]):
        if shot["frames"] < 2 * HANDLE:
            raise PrepError(f"shot {shot['id']}: needs at least {2 * HANDLE} frames for its dissolves")
        before = HANDLE if index > 0 else 0
        frames = before + shot["frames"] + (HANDLE if index < last else 0)

        def entry(clip, shot=shot, before=before, frames=frames):
            label = f"shot {shot['id']}, clip {clip['id']}"
            if "map" in clip:
                target, make = map_job(label, clip["map"], plan_path.parent, before, shot["frames"], frames)
            else:
                target, make = clip_job(label, clip, plan_path.parent, before, frames)
            jobs[media / target] = make
            return {"id": clip["id"], "title": clip["title"], "kind": clip["kind"], "media": f"media/{target}"}

        shots.append({key: shot[key] for key in ("id", "part", "why", "caption", "frames")} | {
            "clip": entry(shot["clip"]),
            "alternatives": [entry(clip) for clip in shot.get("alternatives", [])],
        })

    storyboard = {"title": plan["title"], "handle": HANDLE, "shots": shots}
    song = None
    if "music" in plan:
        song_source = plan_path.parent / plan["music"]
        if not song_source.is_file():
            raise PrepError(f"music: {plan['music']} not found")
        song = media / f"{digest([song_source])}.m4a"
        storyboard["music"] = f"media/{song.name}"

    missing = [(target, make) for target, make in jobs.items() if not target.exists()]
    # Three at a time: more only fight over the drive and the video decoder.
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda job: job[1](job[0]), missing))
    if song and not song.exists():
        copy_music(song_source, song)
    (out / "storyboard.json").write_text(json.dumps(storyboard, indent=2) + "\n")
    return len(missing)


def clip_job(label, clip, folder, before, frames):
    """The file name for a clip or photo, and how to make it."""
    source = folder / clip["source"]
    if not source.is_file():
        raise PrepError(f"{label}: {clip['source']} not found")
    start = start_with_handle(clip.get("start", 0), before)
    # A photo fills the screen. Everything else is shown whole, such as a framed upright photo.
    shape = FILL if clip["kind"] == "photo" else FIT
    return f"{digest([source], start, frames, shape)}.mp4", partial(render, label, source, start, frames, shape)


def map_job(label, settings, folder, before, length, frames):
    """The file name for a rough map, and how to make it."""
    try:
        sources = rough_map.files(settings, folder)
    except rough_map.MapError as error:
        raise PrepError(f"{label}: {error}") from error
    name = digest([*sources, Path(rough_map.__file__)], settings, before, length, frames)
    return f"{name}.mp4", partial(render_map, label, settings, folder, before, length, frames)


def start_with_handle(start, frames):
    """Seconds to start reading at, a few frames early. A clip that starts sooner than that plays slightly late."""
    return max(0, start - frames * 1001 / 24000)


def digest(sources, *settings):
    """A short name that changes when a source or a setting does."""
    key = [value for source in sources for value in (str(source), source.stat().st_mtime_ns)] + list(settings)
    return hashlib.sha256(json.dumps(key).encode()).hexdigest()[:12]


def render(label, source, start, frames, shape, target):
    if source.suffix.lower() in PHOTO_TYPES:
        read = ["-loop", "1", "-framerate", FRAME_RATE, "-i", str(source)]
    else:
        read = ["-hwaccel", "videotoolbox", "-ss", str(start), "-i", str(source)]
    encode(label, read, f"setpts=PTS-STARTPTS,fps={FRAME_RATE},{shape}", frames, target, f"{source.name} from {start} s")


def render_map(label, settings, folder, before, length, frames, target):
    try:
        drawing = rough_map.RoughMap(settings, folder, length / FRAMES_PER_SECOND)
    except rough_map.MapError as error:
        raise PrepError(f"{label}: {error}") from error
    pictures = (drawing.frame((number - before) / FRAMES_PER_SECOND).tobytes() for number in range(frames))
    read = ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{rough_map.WIDTH}x{rough_map.HEIGHT}",
            "-r", FRAME_RATE, "-i", "-"]
    encode(label, read, FIT, frames, target, "map", pictures)


def encode(label, read, look, frames, target, name, pictures=()):
    """Write a video of exactly this many frames, or nothing. Pictures are sent to ffmpeg's input."""
    unfinished = target.with_suffix(".partial.mp4")
    run_ffmpeg(label, [
        "ffmpeg", "-v", "error", "-y", *read, "-an", "-dn", "-map_metadata", "-1",
        "-vf", f"{look},format=yuv420p", "-frames:v", str(frames),
        "-c:v", "h264_videotoolbox", "-b:v", "4M", "-g", "24", "-bf", "0",
        "-video_track_timescale", "24000", "-movflags", "+faststart", str(unfinished),
    ], pictures)
    made = count_frames(unfinished)
    if made != frames:
        unfinished.unlink()
        raise PrepError(f"{label}: {name} is too short ({made} of {frames} frames)")
    unfinished.rename(target)


def copy_music(source, target):
    unfinished = target.with_suffix(".partial.m4a")
    run_ffmpeg("music", ["ffmpeg", "-v", "error", "-y", "-i", str(source), "-map", "0:a:0", "-map_metadata", "-1",
                         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(unfinished)])
    unfinished.rename(target)


def run_ffmpeg(label, command, pictures=()):
    # Errors go to a file: with a pipe, ffmpeg could stop to wait for us while we wait for it.
    with tempfile.TemporaryFile("w+") as errors:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=errors)
        try:
            with process.stdin:
                for picture in pictures:
                    process.stdin.write(picture)
        except BrokenPipeError:
            pass  # ffmpeg stopped early; its error is reported below
        finally:
            code = process.wait()
        if code:
            errors.seek(0)
            raise PrepError(f"{label}: ffmpeg failed: {errors.read().strip()}")


def count_frames(video):
    command = ["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries",
               "stream=nb_read_packets", "-of", "csv=p=0", str(video)]
    output = subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip(",\n")
    return int(output) if output.isdigit() else 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    try:
        print(f"{prepare(sys.argv[1], sys.argv[2])} clips made")
    except PrepError as error:
        sys.exit(f"error: {error}")
