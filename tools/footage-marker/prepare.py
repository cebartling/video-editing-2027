"""Make small copies of recordings that are quick to step through, for the footage marker."""
import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HEIGHT = 1080
FRAMES_BETWEEN_KEYS = 6  # a short gap makes stepping, dragging and playing backward quick
AT_ONCE = 3


def probe(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-of", "json",
         "-show_entries", "stream=nb_frames,r_frame_rate,height", path], capture_output=True, text=True)
    streams = json.loads(result.stdout or "{}").get("streams")
    if not streams:
        raise SystemExit(f"cannot read {path}: {result.stderr.strip() or 'no video in it'}")
    timescale, frame_duration = map(int, streams[0]["r_frame_rate"].split("/"))
    return {"frames": int(streams[0]["nb_frames"]), "height": streams[0]["height"],
            "frame_duration": frame_duration, "timescale": timescale}


def copy(source, target):
    """Make the copy, unless there is one. It gets its name only when it is complete."""
    if target.exists():
        return
    unfinished = target.with_suffix(".partial.mp4")
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-hwaccel", "videotoolbox", "-hwaccel_output_format", "videotoolbox_vld",
         "-i", source, "-map", "0:v:0", "-map", "0:a:0?", "-vf", f"scale_vt=w=-2:h={HEIGHT}",
         "-c:v", "hevc_videotoolbox", "-b:v", "16M", "-g", str(FRAMES_BETWEEN_KEYS), "-bf", "0", "-tag:v", "hvc1",
         "-fps_mode", "passthrough", "-c:a", "aac", "-movflags", "+faststart", unfinished],
        capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(f"cannot copy {source}: {result.stderr.strip()}")
    unfinished.replace(target)


def prepare(source, out):
    target = out / "media" / f"{source.stem}.mp4"
    original = probe(source)
    copy(source, target)
    made = probe(target)
    if made["frames"] != original["frames"]:
        raise SystemExit(f"{target} has {made['frames']} frames, but the recording has {original['frames']}")
    print(f"{source.stem}: {made['frames']} frames", flush=True)
    return {"id": source.stem, "media": f"media/{target.name}", "frames": made["frames"],
            "frame_duration": original["frame_duration"], "timescale": original["timescale"]}


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="the folder to make")
    parser.add_argument("recordings", type=Path, nargs="+")
    parser.add_argument("--title", default="Footage")
    options = parser.parse_args(arguments)

    names = [source.stem for source in options.recordings]
    twice = {name for name in names if names.count(name) > 1}
    if twice:
        raise SystemExit(f"more than one recording is called {', '.join(sorted(twice))}")
    for source in options.recordings:
        if not source.is_file():
            raise SystemExit(f"{source} is not a file")

    (options.out / "media").mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(AT_ONCE) as pool:
        recordings = list(pool.map(lambda source: prepare(source, options.out), options.recordings))
    (options.out / "footage.json").write_text(
        json.dumps({"title": options.title, "recordings": recordings}, indent=2) + "\n")


if __name__ == "__main__":
    main()
