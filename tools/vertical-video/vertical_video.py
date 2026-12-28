# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow"]
# ///
"""Make an upright 1080x1920 video from a shot list, a finished song and finished maps.

usage: vertical_video.py sheet SETTINGS OUT.jpg    three frames of every shot, to check crops and words
       vertical_video.py cover SETTINGS OUT.jpg
       vertical_video.py video SETTINGS OUT.mp4

SETTINGS is a JSON file kept with the ride; source paths in it are relative to it. Each shot becomes a
file in a folder beside it. Shots whose settings have not changed are kept. Sources are only read.
"""
import hashlib
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

import pictures
from pictures import HEIGHT, SIZE, WIDTH, WordsError, ease

FRAME_RATE = "24000/1001"
FRAMES_PER_SECOND = 24000 / 1001
HANDLE = 6  # extra frames on each side of a cut, so a dissolve lasts twice this long
FADE_OUT = 1.2
SLOWED = .8  # drone and phone clips record about 30 frames a second; each frame is used once
SHEET = 225, 400
SHEET_COLUMNS = 12
CLIPS, SLOW_CLIPS = ("gopro", "drone", "phone"), ("drone", "phone")
KINDS = (*CLIPS, "photo", "card", "map")
KEYS = {"id", "kind", "source", "start", "center", "beats", "seconds", "caption", "style", "top", "zoom",
        "backdrop", "backdrop_center"}
BT709 = ["-color_range", "tv", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
PRORES = ["-c:v", "prores_ks", "-profile:v", "3", *BT709]
RAW = ["-f", "rawvideo", "-s", f"{WIDTH}x{HEIGHT}", "-r", FRAME_RATE]
TO_VIDEO = "scale=out_color_matrix=bt709:out_range=tv,format=yuv422p10le"
FROM_HDR = ("zscale=t=linear:npl=170:p=bt709,format=gbrpf32le,tonemap=hable:desat=0,"
            "zscale=t=bt709:m=bt709:r=tv,format=yuv422p10le,")


class VideoError(Exception):
    """A problem with the settings or the sources."""


@dataclass
class Shot:
    settings: dict
    source: Path
    backdrop: Path | None
    before: int  # frames added for the dissolve from the shot before
    frames: int  # with the added frames at both ends
    title: list | None

    def __post_init__(self):
        self.label = f"shot {self.settings['id']}"
        self.kind = self.settings["kind"]

    def words(self):
        """The title or caption as a clear picture, or nothing."""
        try:
            if self.title:
                return pictures.title(self.title)
            if self.settings.get("caption"):
                return pictures.caption(self.settings["caption"], self.settings.get("style", "plain"),
                                        self.settings.get("top"))
        except WordsError as error:
            raise VideoError(f"{self.label}: {error}") from error
        return None

    def shown(self, frame):
        """How much the words show, from 0 to 1."""
        appear, over, leave, gone = (.05, .3, .6, .3) if self.title else (.35, .4, .7, .4)
        second, last = frame / FRAMES_PER_SECOND, self.frames / FRAMES_PER_SECOND
        return ease((second - appear) / over) * (1 - ease((second - (last - leave)) / gone))

    def digest(self):
        """A short name that changes when a setting, a source or this program does."""
        files = [path for path in (self.source, self.backdrop) if path]
        code = [Path(__file__), Path(pictures.__file__), Path(sys.modules["drawing"].__file__)]
        key = [self.settings, self.before, self.frames, self.title,
               [(str(path.resolve()), path.stat().st_mtime_ns) for path in files],
               [hashlib.sha256(path.read_bytes()).hexdigest() for path in code]]
        return hashlib.sha256(json.dumps(key).encode()).hexdigest()[:12]


def cuts(shots, beats, song_seconds):
    """The frame each shot starts on, and the last one's end. Frames come from the running time, so they never drift."""
    frames, beat, second, on_beat = [0], 0, 0.0, True
    for number, shot in enumerate(shots):
        label = f"shot {shot.get('id', number + 1)}"
        if "beats" in shot and "seconds" in shot:
            raise VideoError(f"{label}: has both beats and seconds")
        if "beats" in shot:
            if not on_beat:
                raise VideoError(f"{label}: beats cannot follow seconds")
            if beat + shot["beats"] >= len(beats):
                raise VideoError(f"{label}: the song has only {max(len(beats) - 1 - beat, 0)} beats left")
            beat += shot["beats"]
            second = beats[beat]
        elif "seconds" in shot:
            on_beat = False
            second += shot["seconds"]
        elif number == len(shots) - 1:
            second = song_seconds
        else:
            raise VideoError(f"{label}: needs beats or seconds")
        frames.append(round(second * FRAMES_PER_SECOND))
        if frames[-1] - frames[-2] < 2 * HANDLE:
            raise VideoError(f"{label}: needs at least {2 * HANDLE} frames for its dissolves")
        if frames[-1] > round(song_seconds * FRAMES_PER_SECOND):
            raise VideoError(f"{label}: ends after the song, which lasts {song_seconds:.1f} seconds")
    return frames


def center_at(center, second):
    """Center is one number, or [second, center] pairs to move steadily between."""
    if not isinstance(center, list):
        return center
    if second <= center[0][0]:
        return center[0][1]
    for (start, a), (end, b) in zip(center, center[1:]):
        if second <= end:
            return a + (b - a) * (second - start) / (end - start)
    return center[-1][1]


def read_settings(path):
    path = Path(path)
    try:
        settings = json.loads(path.read_text())
    except FileNotFoundError as error:
        raise VideoError(f"{path} not found") from error
    except json.JSONDecodeError as error:
        raise VideoError(f"{path} is not valid JSON: {error}") from error
    for key in ("music", "shots"):
        if not settings.get(key):
            raise VideoError(f"{path.name}: {key} is missing")
    return path.parent, settings


def existing(folder, name, label):
    path = folder / name
    if not path.is_file():
        raise VideoError(f"{label}: {name} not found")
    return path


def read_shots(folder, settings, song):
    """Every shot, checked, and the frame each one starts on."""
    listed, seen = settings["shots"], set()
    for number, shot in enumerate(listed, 1):
        for key in ("id", "kind", "source"):
            if key not in shot:
                raise VideoError(f"shot {shot.get('id', number)}: {key} is missing")
        label = f"shot {shot['id']}"
        if shot["id"] in seen:
            raise VideoError(f"two shots are called {shot['id']}")
        seen.add(shot["id"])
        if unknown := set(shot) - KEYS:
            raise VideoError(f"{label}: unknown setting: {', '.join(sorted(unknown))}")
        if shot["kind"] not in KINDS:
            raise VideoError(f"{label}: {shot['kind']} is not a kind of shot; use {', '.join(KINDS)}")
        if shot["kind"] == "card" and "backdrop" not in shot:
            raise VideoError(f"{label}: a card needs a backdrop")
        if shot.get("zoom", "in") not in ("in", "out"):
            raise VideoError(f"{label}: zoom is in or out")

    beats = settings["music"].get("beats", [])
    if isinstance(beats, str):
        beats = json.loads(existing(folder, beats, "music").read_text())["beats"]
    frames = cuts(listed, beats, duration(song))
    shots = []
    for number, shot in enumerate(listed):
        label = f"shot {shot['id']}"
        before, after = (HANDLE if number else 0), (HANDLE if number < len(listed) - 1 else 0)
        shots.append(Shot(shot, existing(folder, shot["source"], label),
                          existing(folder, shot["backdrop"], label) if "backdrop" in shot else None,
                          before, before + frames[number + 1] - frames[number] + after,
                          settings.get("title") if number == 0 else None))
        shots[-1].words()  # finds words that do not fit before anything is rendered
    return shots, frames


def make_video(settings_path, out):
    """Write the video and return its length in frames."""
    folder, settings = read_settings(settings_path)
    song = existing(folder, settings["music"]["file"], "music")
    shots, frames = read_shots(folder, settings, song)
    segments = folder / f"{Path(settings_path).stem}-segments"
    segments.mkdir(exist_ok=True)

    wanted = [segments / f"{shot.digest()}.mov" for shot in shots]
    missing = [(shot, target) for shot, target in zip(shots, wanted) if not target.exists()]
    # Three at a time: more only fight over the drive and the video decoder.
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda job: render(*job), missing))
    print(f"{len(missing)} of {len(shots)} shots made")

    join(wanted, frames, song, Path(out))
    for old in set(segments.glob("*.mov")) - set(wanted):
        old.unlink()
    return frames[-1]


def render(shot, target):
    """Write one shot as a file of exactly the right length, or nothing."""
    unfinished = target.with_suffix(".partial.mov")
    words = shot.words()
    if shot.kind in ("photo", "card"):
        command = [*RAW, "-pix_fmt", "rgb24", "-i", "-", "-vf", TO_VIDEO]
        images = still_frames(shot, words)
    else:
        command, look = moving(shot)
        if words:
            command += [*RAW, "-pix_fmt", "rgba", "-i", "-", "-filter_complex",
                        f"[0:v]{look}[shot];[shot][1:v]overlay=format=yuv422p10,format=yuv422p10le"]
            images = (pictures.faded(words, shot.shown(frame)).tobytes() for frame in range(shot.frames))
        else:
            command += ["-vf", look]
            images = ()
    run_ffmpeg(shot.label, ["ffmpeg", "-v", "error", "-y", *command, "-an", "-dn", "-map_metadata", "-1",
                            "-r", FRAME_RATE, "-frames:v", str(shot.frames), *PRORES, str(unfinished)], images)
    made = count_frames(unfinished)
    if made != shot.frames:
        unfinished.unlink()
        raise VideoError(f"{shot.label}: {shot.source.name} is too short ({made} of {shot.frames} frames). "
                         f"With its dissolves the shot lasts {shot.frames / FRAMES_PER_SECOND:.1f} seconds")
    unfinished.rename(target)


def moving(shot):
    """How ffmpeg reads and crops a clip or a map. A map holds its last picture through the dissolves."""
    if shot.kind == "map":
        size = probe(shot.source, "stream=width,height")
        if size != f"{WIDTH},{HEIGHT}":
            raise VideoError(f"{shot.label}: {shot.source.name} is {size.replace(',', 'x')}, not {WIDTH}x{HEIGHT}")
        return ["-i", str(shot.source)], f"setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop={2 * HANDLE},{TO_VIDEO}"
    start, _ = clip_time(shot, 0)
    clock = f"setpts=N/({FRAME_RATE})/TB" if shot.kind in SLOW_CLIPS else f"setpts=PTS-STARTPTS,fps={FRAME_RATE}"
    return ["-hwaccel", "videotoolbox", "-ss", f"{start:.4f}", "-i", str(shot.source)], \
        f"{clock},{crop(shot, center_formula(shot))}"


def clip_time(shot, frame):
    """Where a frame is in its source, in seconds, and in the shot."""
    second = (frame - shot.before) / FRAMES_PER_SECOND
    speed = SLOWED if shot.kind in SLOW_CLIPS else 1
    return max(0, shot.settings.get("start", 0) + second * speed), second


def center_formula(shot):
    """The center for ffmpeg, which counts frames as n."""
    center = shot.settings.get("center", .5)
    if not isinstance(center, list):
        return str(center)
    points = [(round(second * FRAMES_PER_SECOND) + shot.before, place) for second, place in center]
    formula = str(points[-1][1])
    for (start, a), (end, b) in reversed(list(zip(points, points[1:]))):
        formula = f"if(lt(n,{end}),{a}+({b}-{a})*max(n-{start},0)/{end - start},{formula})"
    return formula


def crop(shot, center):
    """A full-height upright slice, as large as the finished picture. HDR clips become ordinary ones."""
    hdr = probe(shot.source, "stream=color_transfer") in ("arib-std-b67", "smpte2084")
    return (f"{FROM_HDR if hdr else ''}crop=w='trunc(ih*9/16/2)*2':h=ih:"
            f"x='min(max(({center})*iw-ow/2,0),iw-ow)':y=0,scale={WIDTH}:{HEIGHT}:flags=lanczos:"
            "in_color_matrix=bt709:out_color_matrix=bt709:out_range=tv,setsar=1,format=yuv422p10le")


def still_drawing(shot):
    """A function that draws the photo or card, zoomed from 0 to 1."""
    photo = pictures.open_photo(shot.source)
    if shot.kind == "card":
        return pictures.Card(photo, pictures.open_photo(shot.backdrop), shot.settings.get("backdrop_center", .5),
                             bool(shot.settings.get("caption"))).draw
    return lambda zoomed: pictures.crop_photo(photo, shot.settings.get("center", .5), zoomed)


def still_frame(shot, draw, words, frame):
    zoomed = frame / (shot.frames - 1)
    image = draw(1 - zoomed if shot.settings.get("zoom") == "out" else zoomed)
    return with_words(image, words, shot.shown(frame))


def still_frames(shot, words):
    draw = still_drawing(shot)
    for frame in range(shot.frames):
        yield still_frame(shot, draw, words, frame).tobytes()


def with_words(image, words, shown=1):
    if not words or not shown:
        return image
    image = image.convert("RGBA")
    image.alpha_composite(pictures.faded(words, shown))
    return image.convert("RGB")


def join(segments, frames, song, out):
    """Join the shots with dissolves centered on the cuts, add the song and fade both out."""
    end = frames[-1] / FRAMES_PER_SECOND
    fade = f"t=out:st={max(end - FADE_OUT, 0):.3f}:d={FADE_OUT}"
    graph = [f"[{number}:v]settb=1/24000,setpts=N*1001,fps={FRAME_RATE},format=yuv422p10le[s{number}]"
             for number in range(len(segments))]
    joined = "s0"
    for number in range(1, len(segments)):
        graph.append(f"[{joined}][s{number}]xfade=transition=fade:duration={2 * HANDLE / FRAMES_PER_SECOND:.6f}:"
                     f"offset={(frames[number] - HANDLE) / FRAMES_PER_SECOND:.6f}[x{number}]")
        joined = f"x{number}"
    graph += [f"[{joined}]fade={fade},format=yuv420p[v]", f"[{len(segments)}:a]afade={fade}[a]"]

    unfinished = out.with_name(f"{out.stem}.partial.mp4")
    inputs = [part for path in [*segments, song] for part in ("-i", str(path))]
    run_ffmpeg("joining", [
        "ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]",
        "-map_metadata", "-1", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-maxrate", "25M",
        "-bufsize", "50M", "-profile:v", "high", *BT709, "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
        "-t", f"{end:.6f}", "-movflags", "+faststart", str(unfinished)])
    made = count_frames(unfinished)
    if made != frames[-1]:
        unfinished.unlink()
        raise VideoError(f"the joined video has {made} frames, not {frames[-1]}")
    unfinished.rename(out)


def make_cover(settings_path, out):
    folder, settings = read_settings(settings_path)
    cover = settings.get("cover")
    if not cover:
        raise VideoError("cover is missing")
    photo = pictures.open_photo(existing(folder, cover["source"], "cover"))
    try:
        words = pictures.title(cover.get("title", settings.get("title", [])))
    except WordsError as error:
        raise VideoError(f"cover: {error}") from error
    with_words(pictures.crop_photo(photo, cover.get("center", .5)), words).save(out, quality=93)


def make_sheet(settings_path, out):
    """The start, middle and end of every shot, with its words, in rows from left to right."""
    folder, settings = read_settings(settings_path)
    shots, _ = read_shots(folder, settings, existing(folder, settings["music"]["file"], "music"))
    jobs = [(shot, frame) for shot in shots
            for frame in (shot.before, shot.frames // 2, shot.frames - 1 - HANDLE)]
    with ThreadPoolExecutor(3) as pool:
        images = list(pool.map(lambda job: single_frame(*job).resize(SHEET, Image.LANCZOS), jobs))
    columns = min(SHEET_COLUMNS, len(images))
    sheet = Image.new("RGB", (columns * SHEET[0], -(-len(images) // columns) * SHEET[1]))
    for number, image in enumerate(images):
        sheet.paste(image, (number % columns * SHEET[0], number // columns * SHEET[1]))
    sheet.save(out, quality=88)


def single_frame(shot, frame):
    """One frame of a shot, always with its words."""
    if shot.kind in ("photo", "card"):
        image = still_frame(shot, still_drawing(shot), None, frame)
    else:
        if shot.kind == "map":
            start, look = frame / FRAMES_PER_SECOND, moving(shot)[1]
        else:
            start, second = clip_time(shot, frame)
            look = crop(shot, center_at(shot.settings.get("center", .5), second))
        raw = run_ffmpeg(shot.label, ["ffmpeg", "-v", "error", "-ss", f"{start:.4f}", "-i", str(shot.source),
                                      "-vf", f"{look},scale=in_color_matrix=bt709:in_range=tv", "-frames:v", "1",
                                      "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
        if not raw:
            raise VideoError(f"{shot.label}: {shot.source.name} has nothing at {start:.1f} seconds")
        image = Image.frombytes("RGB", SIZE, raw)
    return with_words(image, shot.words())


def run_ffmpeg(label, command, images=()):
    """Run ffmpeg, sending it any images, and return what it writes."""
    # Output and errors go to files: with pipes, ffmpeg could stop to wait for us while we wait for it.
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=output, stderr=errors)
        try:
            with process.stdin:
                for image in images:
                    process.stdin.write(image)
        except BrokenPipeError:
            pass  # ffmpeg stopped early; its error or the frame count says why
        finally:
            code = process.wait()
        if code:
            errors.seek(0)
            raise VideoError(f"{label}: ffmpeg failed: {errors.read().decode(errors='replace').strip()}")
        output.seek(0)
        return output.read()


def probe(path, entries, *options):
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0", *options, "-show_entries", entries,
               "-of", "csv=p=0", str(path)]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise VideoError(f"{path.name} cannot be read: {result.stderr.strip()}")
    return result.stdout.strip(",\n")


def count_frames(video):
    counted = probe(video, "stream=nb_read_packets", "-count_packets")
    return int(counted) if counted.isdigit() else 0


def duration(song):
    return float(probe(song, "format=duration"))


COMMANDS = {"sheet": make_sheet, "cover": make_cover, "video": make_video}

if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)
    try:
        COMMANDS[sys.argv[1]](sys.argv[2], sys.argv[3])
    except VideoError as error:
        sys.exit(f"error: {error}")
    print(sys.argv[3])
