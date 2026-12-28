"""The clips: when they were really recorded, how hard they shook, and the hardest hits."""
import json
import re
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import gpmf
from ride import SurveyError

GRAVITY = 9.81
BLOCK = 1.001  # seconds of telemetry in a block
GPS_EPOCH = datetime(2000, 1, 1, tzinfo=timezone.utc).timestamp()
SEARCH = 300  # seconds the camera's clock may be wrong either way, when there is no GPS
CLEAR_MATCH, CLEAR_LEAD = .4, .1  # how well shake must match speed, and by how much it must beat the next best
SAME_MOMENT = 8  # seconds
GOPRO = re.compile(r"G[XH](\d\d)(\d{4})$")  # a long recording is split into chapters: GX01..., GX02...


@dataclass
class Clip:
    name: str
    kind: str
    path: Path
    created: float | None  # by the camera's own clock
    seconds: float
    looks: str
    gps_start: float | None = None
    start: float | None = None  # by the ride's clock
    peaks: np.ndarray = field(default_factory=lambda: np.zeros(0))  # hardest hit in each second, in g
    shakes: np.ndarray = field(default_factory=lambda: np.zeros(0))  # how much the force varied

    def read_motion(self, data):
        blocks = gpmf.read(data)
        forces = [np.linalg.norm(block.motion, axis=1) / GRAVITY if block.motion is not None else np.zeros(1)
                  for block in blocks]
        self.peaks = np.array([force.max() for force in forces])
        self.shakes = np.array([force.std() for force in forces])
        starts = []
        for number, block in enumerate(blocks):
            if block.gps:
                *_, day, second, dop, fix = block.gps[len(block.gps) // 2]
                if fix >= 3 and dop < 3:
                    starts.append(GPS_EPOCH + day * 86400 + second - (number * BLOCK + .5))
        self.gps_start = float(np.median(starts)) if starts else None


@dataclass
class ClockError:
    fast: float  # seconds the camera's clock is ahead
    how: str
    sure: bool


@dataclass
class Impact:
    force: float
    clip: Clip
    second: int


def read_clip(path, kind, telemetry):
    """What a video file says about itself. GoPro telemetry is copied to a folder the first time."""
    command = ["ffprobe", "-v", "error", "-show_entries", "format=duration:format_tags=creation_time:"
               "stream=index,codec_type,codec_name,codec_tag_string,width,height,avg_frame_rate", "-of", "json",
               str(path)]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise SurveyError(f"cannot read {path}: {result.stderr.strip()}")
    found = json.loads(result.stdout)
    picture = next((stream for stream in found["streams"] if stream["codec_type"] == "video"), None)
    if not picture:
        raise SurveyError(f"{path} has no picture")
    created = found["format"].get("tags", {}).get("creation_time")
    top, bottom = map(int, picture["avg_frame_rate"].split("/"))
    clip = Clip(path.stem, kind, path, datetime.fromisoformat(created).timestamp() if created else None,
                float(found["format"]["duration"]),
                f"{picture['width']}x{picture['height']} {picture['codec_name']}, {top / (bottom or 1):.4g} fps")
    if kind == "gopro":
        copy = telemetry / f"{path.stem}.gpmf"
        track = next((stream["index"] for stream in found["streams"] if stream["codec_tag_string"] == "gpmd"), None)
        if track is not None and not copy.exists():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-map", f"0:{track}", "-c", "copy", "-f",
                            "rawvideo", str(copy)], check=True, stdin=subprocess.DEVNULL)
        if copy.exists():
            clip.read_motion(copy.read_bytes())
    return clip


def camera_starts(clips):
    """When each clip started by the camera's clock. Every chapter of a recording carries the first one's time."""
    starts, recorded = {}, {}
    for clip in sorted(clips, key=lambda clip: clip.name):
        chapter = GOPRO.match(clip.name)
        recording = chapter[2] if chapter else clip.name
        starts[clip.name] = None if clip.created is None else clip.created + recorded.get(recording, 0)
        recorded[recording] = recorded.get(recording, 0) + clip.seconds
    return starts


def clock_error(clips, ride):
    """How far ahead the GoPro's clock is: from its GPS, or by matching its shake to the ride's speed."""
    starts = camera_starts(clips)
    errors = [starts[clip.name] - clip.gps_start for clip in clips
              if clip.gps_start is not None and starts[clip.name] is not None]
    if errors:
        return ClockError(float(np.median(errors)), f"from the GPS in {len(errors)} of {len(clips)} clips, which "
                          f"differ by {max(errors) - min(errors):.1f} seconds", True)
    shaken = [(starts[clip.name], clip.shakes) for clip in clips if len(clip.shakes) and starts[clip.name] is not None]
    unknown = ClockError(0, "not known: no GPS, and no clear match between shake and speed", False)
    if not shaken or ride is None:
        return unknown
    seconds = np.concatenate([start + np.arange(len(shakes)) + .5 for start, shakes in shaken])
    shakes = np.minimum(np.concatenate([shakes for _, shakes in shaken]), .3)
    tries = np.arange(-SEARCH, SEARCH + 1)
    match = np.array([likeness(shakes, speed_at(ride, seconds - fast)) for fast in tries])
    best = int(match.argmax())
    rival = match[np.abs(tries - tries[best]) > 30].max()
    if match[best] < CLEAR_MATCH or match[best] - rival < CLEAR_LEAD:
        return unknown
    return ClockError(float(tries[best]), f"by matching shake to speed: {match[best]:.2f}, where 1 is perfect; the "
                      f"next best was {rival:.2f}", True)


def speed_at(ride, times):
    """Speed up to 3 meters a second, and none while the computer was paused."""
    index = np.minimum(np.searchsorted(ride.times, times), len(ride.times) - 1)
    return np.where(np.abs(ride.times[index] - times) < 2, np.minimum(ride.speeds[index], 3), 0)


def likeness(a, b):
    return np.corrcoef(a, b)[0, 1] if a.std() > 1e-6 and b.std() > 1e-6 else 0


def place(clips, fast):
    """Set when each GoPro clip really started, from its own GPS where it has it."""
    starts = camera_starts(clips)
    for clip in clips:
        started = starts[clip.name]
        clip.start = clip.gps_start if clip.gps_start is not None else None if started is None else started - fast


def impacts(clips, count):
    """The hardest hits, leaving out weaker ones from the same moment."""
    found = []
    for hit in sorted((Impact(round(float(force), 1), clip, second) for clip in clips
                       for second, force in enumerate(clip.peaks)), key=lambda hit: -hit.force):
        if len(found) == count:
            break
        if not any(hit.clip is other.clip and abs(hit.second - other.second) < SAME_MOMENT for other in found):
            found.append(hit)
    return found
