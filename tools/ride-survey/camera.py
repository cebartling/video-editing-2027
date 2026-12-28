"""The clips: when they were really recorded, how hard they shook, and the hardest hits."""
import json
import re
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import dji
import gpmf
from ride import SurveyError

GRAVITY = 9.81
BLOCK = 1.001  # seconds of telemetry in a block
GPS_EPOCH = datetime(2000, 1, 1, tzinfo=timezone.utc).timestamp()
SEARCH = 300  # seconds the camera's clock may be wrong either way, when there is no GPS
CLEAR_MATCH, CLEAR_LEAD = .4, .1  # how well shake must match speed, and by how much it must beat the next best
BESIDE = 30  # meters between the drone and the rider, at most, when the clock is right
FLEW = 20  # meters a drone must cover for its clip to say anything about time
NO_FARTHER = 3  # meters; clocks that bring the drone this close to the best are as good
FAR = 1e6  # meters, where the ride has no record
AGREE = 10  # seconds that good clocks may differ by, in one clip or between clips
FULL_SIZE, FULL_RATE = 3840, 20  # pixels and megabits a second, at least, in a clip straight from the drone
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
    width: int = 0
    height: int = 0
    rate: float = 0  # megabits a second
    flight_data: bool = False
    places: np.ndarray = field(default_factory=lambda: np.zeros((0, 3)))  # second, latitude and longitude of a drone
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
    """What a video file says about itself. Telemetry is copied to a folder the first time."""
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
                f"{picture['width']}x{picture['height']} {picture['codec_name']}, {top / (bottom or 1):.4g} fps",
                picture["width"], picture["height"])
    clip.rate = path.stat().st_size * 8 / 1e6 / clip.seconds
    if kind == "gopro":
        if data := copy_track(path, found["streams"], "gpmd", telemetry / f"{path.stem}.gpmf"):
            clip.read_motion(data)
    elif kind == "drone":
        if data := copy_track(path, found["streams"], "djmd", telemetry / f"{path.stem}.djmd"):
            clip.flight_data, clip.places = True, dji.read(data, clip.seconds)
    return clip


def copy_track(path, streams, tag, copy):
    """The data in the track with this tag, if there is one."""
    track = next((stream["index"] for stream in streams if stream["codec_tag_string"] == tag), None)
    if track is not None and not copy.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-map", f"0:{track}", "-c", "copy", "-f",
                        "rawvideo", str(copy)], check=True, stdin=subprocess.DEVNULL)
    return copy.read_bytes() if copy.exists() else b""


def signs_of_compression(clip):
    """Why a drone clip may be a copy that an app or a website made smaller."""
    signs = []
    if max(clip.width, clip.height) < FULL_SIZE:
        signs.append("smaller than 4K")
    if clip.rate < FULL_RATE:
        signs.append(f"only {clip.rate:.0f} Mbps")
    if not clip.flight_data:
        signs.append("no flight data")
    return signs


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


def drone_clock_error(clips, ride):
    """How far ahead the drone's clock is: the error that puts it beside the rider while the bike moved."""
    found = [fast for clip in clips if (fast := beside_rider(clip, ride)) is not None]
    if not found:
        return ClockError(0, "not known: no clip shows it following a moving bike", False)
    if max(found) - min(found) > AGREE:
        return ClockError(0, f"not known: its clips give answers from {min(found):.0f} to {max(found):.0f} seconds",
                          False)
    return ClockError(float(np.median(found)), f"from where it flew beside the rider in {len(found)} "
                      f"clip{'s' if len(found) > 1 else ''}, good to a few seconds", True)


def beside_rider(clip, ride):
    """The clock error that brings the drone closest to the rider, or None if there is no single best one."""
    if ride is None or clip.created is None or not len(clip.places):
        return None
    drone, rider = ride.flat(*clip.places[:, 1:].T), ride.flat(ride.lats, ride.lons)
    if np.hypot(*np.ptp(drone, axis=0)) < FLEW:
        return None
    tries, away = np.arange(-SEARCH, SEARCH + 1), []
    for fast in tries:
        times = clip.created - fast + clip.places[:, 0]
        there = np.column_stack([np.interp(times, ride.times, side) for side in rider.T])
        away.append(np.median(np.where(recorded_at(ride, times), np.hypot(*(drone - there).T), FAR)))
    away = np.array(away)
    good = tries[away <= away.min() + NO_FARTHER]
    return float(tries[away.argmin()]) if away.min() < BESIDE and np.ptp(good) <= AGREE else None


def recorded_at(ride, times):
    """Whether the ride has a record close to each time."""
    index = np.minimum(np.searchsorted(ride.times, times), len(ride.times) - 1)
    return np.abs(ride.times[index] - times) < 2


def speed_at(ride, times):
    """Speed up to 3 meters a second, and none while the computer was paused."""
    index = np.minimum(np.searchsorted(ride.times, times), len(ride.times) - 1)
    return np.where(recorded_at(ride, times), np.minimum(ride.speeds[index], 3), 0)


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
