"""Make the small video files that storyboard-viewer plays.

usage: storyboard_prep.py PLAN OUT

PLAN is a JSON shot list; source paths in it are relative to PLAN. Every choice for a shot
becomes a video of the shot's exact length, photos included, plus a few extra frames at each
end that meets another shot, for the dissolve. OUT gets storyboard.json and media/. Files whose
settings have not changed are kept. Sources are only read.
"""
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FRAME_RATE = "24000/1001"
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

    jobs, shots = [], []
    last = len(plan["shots"]) - 1
    for index, shot in enumerate(plan["shots"]):
        if shot["frames"] < 2 * HANDLE:
            raise PrepError(f"shot {shot['id']}: needs at least {2 * HANDLE} frames for its dissolves")
        before = HANDLE if index > 0 else 0
        frames = before + shot["frames"] + (HANDLE if index < last else 0)

        def entry(clip, shot=shot, before=before, frames=frames):
            label = f"shot {shot['id']}, clip {clip['id']}"
            source = plan_path.parent / clip["source"]
            if not source.is_file():
                raise PrepError(f"{label}: {clip['source']} not found")
            start = start_with_handle(clip.get("start", 0), before)
            # A photo fills the screen. Everything else is shown whole, such as a framed upright photo.
            shape = FILL if clip["kind"] == "photo" else FIT
            target = media / f"{digest(source, start, frames, shape)}.mp4"
            jobs.append((label, source, start, frames, shape, target))
            return {"id": clip["id"], "title": clip["title"], "kind": clip["kind"], "media": f"media/{target.name}"}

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
        song = media / f"{digest(song_source)}.m4a"
        storyboard["music"] = f"media/{song.name}"

    missing = list({job[-1]: job for job in jobs if not job[-1].exists()}.values())
    # Three at a time: more only fight over the drive and the video decoder.
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda job: render(*job), missing))
    if song and not song.exists():
        copy_music(song_source, song)
    (out / "storyboard.json").write_text(json.dumps(storyboard, indent=2) + "\n")
    return len(missing)


def start_with_handle(start, frames):
    """Seconds to start reading at, a few frames early. A clip that starts sooner than that plays slightly late."""
    return max(0, start - frames * 1001 / 24000)


def digest(source, *settings):
    """A short name that changes when the source or its settings do."""
    key = [str(source), source.stat().st_mtime_ns, *settings]
    return hashlib.sha256(json.dumps(key).encode()).hexdigest()[:12]


def render(label, source, start, frames, shape, target):
    if source.suffix.lower() in PHOTO_TYPES:
        read = ["-loop", "1", "-framerate", FRAME_RATE, "-i", str(source)]
    else:
        read = ["-hwaccel", "videotoolbox", "-ss", str(start), "-i", str(source)]
    partial = target.with_suffix(".partial.mp4")
    command = [
        "ffmpeg", "-v", "error", "-y", *read, "-an", "-dn", "-map_metadata", "-1",
        "-vf", f"setpts=PTS-STARTPTS,fps={FRAME_RATE},{shape},format=yuv420p", "-frames:v", str(frames),
        "-c:v", "h264_videotoolbox", "-b:v", "4M", "-g", "24", "-bf", "0",
        "-video_track_timescale", "24000", "-movflags", "+faststart", str(partial),
    ]
    run_ffmpeg(label, command)
    made = count_frames(partial)
    if made != frames:
        partial.unlink()
        raise PrepError(f"{label}: {source.name} is too short ({made} of {frames} frames from {start} s)")
    partial.rename(target)


def copy_music(source, target):
    partial = target.with_suffix(".partial.m4a")
    run_ffmpeg("music", ["ffmpeg", "-v", "error", "-y", "-i", str(source), "-map", "0:a:0", "-map_metadata", "-1",
                         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(partial)])
    partial.rename(target)


def run_ffmpeg(label, command):
    result = subprocess.run(command, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if result.returncode:
        raise PrepError(f"{label}: ffmpeg failed: {result.stderr.strip()}")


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
