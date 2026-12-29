# /// script
# requires-python = ">=3.12"
# dependencies = ["fitdecode", "numpy", "pillow"]
# ///
"""Survey a day's ride: put the clips, photos and ride files on one timeline, and show what they cover.

usage: survey.py measure SETTINGS
       survey.py sheets SETTINGS [--every SECONDS]
       survey.py clips SETTINGS 448:24 0019:1:30 ...
       survey.py moments SETTINGS
       survey.py outline SETTINGS

SETTINGS is a JSON file in a folder of its own, kept with the ride. The results go beside it. measure
writes report.md, measurements.json and route.gpx, and joined.png if it fills missing stretches. sheets
makes contact sheets. clips shows a few frames from each moment you might use: the clip, then where it
starts, in seconds or minutes and seconds. moments suggests clips for the video, and keeps what was
decided about them in moments.json. outline checks outline.json, the story in parts, against what was
recorded, and writes outline.md to read and approve. Sources are only read.
"""
import argparse
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import numpy as np
from PIL import Image

import camera
import join
import moments
import outline
import sheets
from camera import ClockError
from ride import METERS_PER_DEGREE, METERS_PER_MILE, Ride, SurveyError, read_rides

KEYS = {"time_zone", "media", "rides", "planned", "places", "camera_fast", "drone_fast", "phone_fast",
        "fill_from", "clip_starts"}
GOPRO, DRONE = re.compile(r"G[XH]\d{6}$"), re.compile(r"dji", re.IGNORECASE)
VIDEOS, PHOTOS = (".mp4", ".mov"), (".jpg", ".jpeg", ".heic", ".png")
KINDS = ("gopro", "drone", "phone")
TAKEN, OFFSET, EXIF, GPS = 0x9003, 0x9011, 0x8769, 0x8825
IMPACTS = 16
UNSEEN = 20 * 60  # seconds without a clip or photo worth mentioning
NEAR_STOP, NEAR_ROUTE = 1500, 900  # meters
FEET = 3.28084
DRONE_EVERY = 3  # seconds between frames; drone and phone clips are short
MOMENT = re.compile(r"([^:]+):(?:(\d+):)?(\d+(?:\.\d+)?)$")


@dataclass
class Photo:
    name: str
    path: Path  # a JPEG copy
    start: float | None
    place: tuple | None = None  # latitude and longitude
    kind: str = "photo"
    seconds: float = 0


@dataclass
class Day:
    folder: Path
    zone: ZoneInfo
    clips: list
    photos: list
    live: int  # short clips that belong to a photo
    unused: list
    ride: Ride | None
    clocks: dict  # the error of each kind of camera
    planned: list
    places: list
    fills: list
    set_by_hand: int  # clips whose start is in the settings

    def clock_time(self, time, form="%H:%M:%S"):
        return datetime.fromtimestamp(round(time), self.zone).strftime(form)

    def mile(self, time, before=""):
        mile = self.ride.mile_at(time) if self.ride and time is not None else None
        if mile is None:
            return ""
        return before + ("~" if self.ride.guessed_at(time) else "") + f"{mile:.1f}"

    def of(self, *kinds):
        return [clip for clip in self.clips if clip.kind in kinds]


def read_settings(path):
    path = Path(path)
    try:
        settings = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise SurveyError(f"cannot read {path}: {error}") from error
    if unknown := set(settings) - KEYS:
        raise SurveyError(f"unknown setting: {', '.join(sorted(unknown))}")
    for key in ("time_zone", "media"):
        if not settings.get(key):
            raise SurveyError(f"{key} is missing")
    return path.resolve().parent, settings


def survey(settings_path):
    """Read everything the settings name."""
    folder, settings = read_settings(settings_path)
    try:
        zone = ZoneInfo(settings["time_zone"])
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise SurveyError(f"{settings['time_zone']} is not a time zone, like America/Denver") from error
    ride = read_rides([folder / name for name in settings["rides"]]) if settings.get("rides") else None

    videos, pictures, unused = sort_files(folder, settings["media"])
    stems = {path.stem for path in pictures}
    live = [path for path, kind in videos if kind == "phone" and path.stem in stems]
    telemetry, copies = folder / "telemetry", folder / "photos"
    telemetry.mkdir(exist_ok=True)
    copies.mkdir(exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        clips = list(pool.map(lambda video: camera.read_clip(*video, telemetry),
                              [video for video in videos if video[0] not in live]))
        photos = list(pool.map(lambda path: read_photo(path, copies, zone), pictures))

    starts = read_starts(settings.get("clip_starts", {}), clips, zone)
    gopros = [clip for clip in clips if clip.kind == "gopro" and clip.name not in starts]
    if "camera_fast" in settings:
        clock = from_settings(settings["camera_fast"])
        for clip in gopros:
            clip.gps_start = None
    else:
        clock = camera.clock_error(gopros, ride)
    camera.place(gopros, clock.fast)
    drones = [clip for clip in clips if clip.kind == "drone" and clip.name not in starts]
    clocks = {"gopro": clock,
              "drone": from_settings(settings["drone_fast"]) if "drone_fast" in settings
              else camera.drone_clock_error(drones, ride),
              "phone": from_settings(settings.get("phone_fast", 0))}
    for clip in clips:
        if clip.kind != "gopro" and clip.created is not None:
            clip.start = clip.created - clocks[clip.kind].fast
        clip.start = starts.get(clip.name, clip.start)
    for photo in photos:
        if photo.start is not None:
            photo.start -= clocks["phone"].fast
    fills = []
    if settings.get("fill_from"):
        if not ride:
            raise SurveyError("fill_from needs a ride file to fill")
        ride, fills = join.fill(ride, folder / settings["fill_from"], photos)
        join.draw(ride, folder / settings["fill_from"], photos, folder / "joined.png")
    return Day(folder, zone, in_order(clips), in_order(photos), len(live), unused, ride, clocks,
               [folder / name for name in settings.get("planned", [])],
               read_places([folder / name for name in settings.get("places", [])]), fills, len(starts))


def read_starts(starts, clips, zone):
    """The clips whose start is in the settings, for a camera that lost its clock."""
    if unknown := set(starts) - {clip.name for clip in clips}:
        raise SurveyError(f"clip_starts: no clip is called {', '.join(sorted(unknown))}")
    found = {}
    for name, start in starts.items():
        try:
            found[name] = datetime.fromisoformat(start).replace(tzinfo=zone).timestamp()
        except ValueError as error:
            raise SurveyError(f"clip_starts: {start} is not a date and time, like 2024-05-01 09:05:00") from error
    return found


def from_settings(fast):
    return ClockError(fast, "from the settings", True)


def in_order(sources):
    """By time, with those that have none at the end."""
    return sorted(sources, key=lambda source: (source.start is None, source.start or 0, source.name))


def sort_files(folder, names):
    """The videos with their kind, the photos, and the files of no use. Folders inside are not searched."""
    videos, pictures, unused, seen = [], [], [], {}
    for name in names:
        if not (folder / name).is_dir():
            raise SurveyError(f"{name} is not a folder")
        for path in sorted((folder / name).iterdir()):
            if path.name.startswith(".") or path.is_dir():
                continue
            ending = path.suffix.lower()
            if ending not in VIDEOS + PHOTOS:
                unused.append(path.name)
                continue
            key = path.stem, ending in VIDEOS
            if key in seen:
                raise SurveyError(f"{path} and {seen[key]} have the same name")
            seen[key] = path
            if ending in PHOTOS:
                pictures.append(path)
            else:
                videos.append((path, "gopro" if GOPRO.match(path.stem) else "drone" if DRONE.match(path.stem)
                               else "phone"))
    subtitles = {f"{path.stem}.srt".lower() for path, kind in videos if kind == "drone"}
    return videos, pictures, [name for name in unused if name.lower() not in subtitles]


def read_photo(path, copies, zone):
    """Copy the photo as a JPEG and read when it was taken. The phone usually says which time zone it was in."""
    copy = copies / f"{path.stem}.jpg"
    if not copy.exists():
        result = subprocess.run(["sips", "-s", "format", "jpeg", "-Z", "2000", str(path), "--out", str(copy)],
                                capture_output=True, text=True)
        if result.returncode or not copy.exists():
            raise SurveyError(f"cannot read {path}: {result.stderr.strip()}")
    with Image.open(copy) as image:
        exif = image.getexif()
        details, gps = exif.get_ifd(EXIF), exif.get_ifd(GPS)
    place = (degrees(gps[2], gps[1] == "S"), degrees(gps[4], gps[3] == "W")) if {1, 2, 3, 4} <= set(gps) else None
    if TAKEN not in details:
        return Photo(path.stem, copy, None, place)
    taken = datetime.strptime(details[TAKEN], "%Y:%m:%d %H:%M:%S")
    if OFFSET in details:
        taken = datetime.fromisoformat(f"{taken.isoformat()}{details[OFFSET]}")
    else:
        taken = taken.replace(tzinfo=zone)
    return Photo(path.stem, copy, taken.timestamp(), place)


def degrees(parts, negative):
    """Degrees, minutes and seconds as one number."""
    whole, minutes, seconds = map(float, parts)
    return (whole + minutes / 60 + seconds / 3600) * (-1 if negative else 1)


def read_places(paths):
    """Name, kind, latitude and longitude from the USGS lists of place names."""
    places = []
    for path in paths:
        try:
            lines = path.read_text(encoding="utf-8-sig").splitlines()
        except OSError as error:
            raise SurveyError(f"cannot read {path}: {error}") from error
        for line in lines[1:]:
            cells = line.split("|")
            if len(cells) > 16 and cells[15] and cells[16]:
                places.append((cells[1], cells[2], float(cells[15]), float(cells[16])))
    return places


def measure(settings_path):
    """Write the report, the measurements and the route."""
    day = survey(settings_path)
    parts = [sources(day), clock(day)]
    parts += [drone_clips(day)] if day.of("drone") else []
    if day.ride:
        parts += [ride_summary(day), pauses(day)]
        parts += [planned_routes(day)] if day.planned else []
        parts += [near_route(day)] if day.places else []
        day.ride.write_gpx(day.folder / "route.gpx")
    parts += [hits(day), coverage(day), timeline(day)]
    report = "\n\n".join(parts) + "\n"
    (day.folder / "report.md").write_text(report)
    (day.folder / "measurements.json").write_text(json.dumps({
        "camera_fast": day.clocks["gopro"].fast,
        "drone_fast": day.clocks["drone"].fast,
        "phone_fast": day.clocks["phone"].fast,
        "clips": [{"name": clip.name, "kind": clip.kind, "source": str(clip.path), "start": clip.start,
                   "seconds": clip.seconds, "moving": moving(day, clip), "peaks": clip.peaks.round(2).tolist(),
                   "shakes": clip.shakes.round(3).tolist()} for clip in day.clips],
        "photos": [{"name": photo.name, "copy": str(photo.path), "start": photo.start} for photo in day.photos],
    }) + "\n")
    print(report.split("\n\n## The day")[0])
    print(f"\nThe whole day, clip by clip, is in {day.folder / 'report.md'}")


def table(titles, rows):
    return "\n".join("| " + " | ".join(map(str, row)) + " |" for row in [titles, ["---"] * len(titles), *rows])


def minutes(seconds):
    return f"{seconds / 60:.0f} min"


def moving(day, clip):
    """Whether the bike was moving in each second of a clip."""
    if not day.ride or clip.start is None:
        return []
    return day.ride.moving_at(clip.start + np.arange(int(clip.seconds)) + .5).tolist()


def sources(day):
    rows = []
    for kind in KINDS:
        clips = day.of(kind)
        if clips:
            looks = "; ".join(sorted({clip.looks for clip in clips}))
            rows.append([kind, f"{len(clips)} clips", minutes(sum(clip.seconds for clip in clips)), looks])
    if day.photos:
        rows.append(["photo", len(day.photos), "", f"Live Photo clips left out: {day.live}" if day.live else ""])
    lines = ["# Survey", "", "## Sources", "", table(["Source", "Amount", "Length", "Details"], rows)]
    lost = [source.name for source in day.clips + day.photos if source.start is None]
    if lost:
        lines += ["", f"No time in the file, so not on the timeline: {', '.join(lost)}"]
    if day.unused:
        lines += ["", f"Not used: {', '.join(day.unused)}"]
    return "\n".join(lines)


def clock(day):
    lines = ["## Clocks", ""]
    for kind, name, setting in (("gopro", "GoPro", "camera_fast"), ("drone", "drone", "drone_fast")):
        if day.of(kind):
            error = day.clocks[kind]
            found = clock_found(name, error) if error.sure \
                else f"**The {name}'s clock error is {error.how}.** Its times below may be off."
            lines.append(f"- {found} If that looks wrong, set `{setting}` in the settings.")
    if day.set_by_hand:
        lines.append(f"- The start of {day.set_by_hand} clip{'s' if day.set_by_hand > 1 else ''} is from the settings, "
                     "in `clip_starts`.")
    if day.of("phone") or day.photos:
        phone = day.clocks["phone"]
        lines.append("- " + (clock_found("phone", phone) if phone.fast else "Phone times are as the files give them. "
                             "If they look wrong, set `phone_fast` in the settings."))
    return "\n".join(lines)


def clock_found(name, error):
    return f"The {name}'s clock is {abs(error.fast):.1f} seconds {'fast' if error.fast >= 0 else 'slow'}, {error.how}."


def drone_clips(day):
    """Whether each clip came straight from the drone, or lost quality on the way."""
    rows = []
    for clip in day.of("drone"):
        signs = camera.signs_of_compression(clip)
        rows.append([clip.name, f"{clip.width}x{clip.height}", f"{clip.rate:.0f}", flight_data(clip),
                     f"**May be a compressed copy:** {', '.join(signs)}" if signs else ""])
    return "## Drone clips\n\n" + table(["Clip", "Size", "Mbps", "Flight data", "Check"], rows)


def flight_data(clip):
    subtitles = any(clip.path.with_suffix(ending).exists() for ending in (".SRT", ".srt"))
    found = ["in the clip" + ("" if len(clip.places) else ", without places")] if clip.flight_data else []
    return " and ".join(found + [".SRT"] * subtitles) or "none"


def ride_summary(day):
    ride = day.ride
    moved = np.minimum(np.diff(ride.times), 2)[ride.speeds[:-1] > 1].sum()
    high, low = int(ride.heights.argmax()), int(ride.heights.argmin())
    every = range(0, int(ride.miles[-1]) + 1, 2)
    added = sum(fill.meters or 0 for fill in day.fills) / METERS_PER_MILE
    length = f"about {ride.miles[-1]:.1f} miles, {added:.1f} of them filled in from the planned route" if added \
        else f"{ride.miles[-1]:.1f} miles"
    profile = [[mile, day.clock_time(ride.times[at], "%H:%M"), f"{ride.heights[at] * FEET:,.0f}"]
               if ride.miles[at] - mile < .5 else [mile, "", "not recorded"]
               for mile in every for at in [min(int(np.searchsorted(ride.miles, mile)), len(ride.miles) - 1)]]
    return "\n".join([
        "## The ride", "",
        f"- {day.clock_time(ride.times[0], '%B %-d, %Y, %H:%M')} to {day.clock_time(ride.times[-1], '%H:%M')}: "
        f"{length}, {(ride.times[-1] - ride.times[0]) / 3600:.1f} hours, moving for "
        f"{moved / 3600:.1f}",
        f"- Highest {ride.heights[high] * FEET:,.0f} ft at mile {ride.miles[high]:.1f}, lowest "
        f"{ride.heights[low] * FEET:,.0f} ft at mile {ride.miles[low]:.1f}. A bike computer's heights drift",
        f"- Fastest {ride.speeds.max() * 3600 / METERS_PER_MILE:.1f} mph at mile "
        f"{ride.miles[ride.speeds.argmax()]:.1f}", "",
        table(["Mile", "Time", "Feet"], profile)])


def pauses(day):
    lines, missing = ["## Stops and missing stretches", ""], [gap for gap in day.ride.gaps if gap.missing]
    for gap in missing:
        inside = sum(gap.start < photo.start < gap.end for photo in day.photos if photo.start is not None)
        lines.append(f"- **Missing: {day.clock_time(gap.start, '%H:%M')} to {day.clock_time(gap.end, '%H:%M')}.** The "
                     f"ride went on for {gap.meters / METERS_PER_MILE:.1f} miles in a straight line and "
                     f"{gap.climbed * FEET:+,.0f} ft without being recorded. Photos taken then: {inside}"
                     + "".join(filled(fill) for fill in day.fills if fill.gap.index == gap.index))
    if not missing:
        lines.append("Nothing is missing from the ride file.")
    elif not day.fills:
        lines += ["", "To fill this in, name a planned route as `fill_from` in the settings."]
    stops = [[day.clock_time(stop.start, "%H:%M"), minutes(stop.end - stop.start),
              f"{day.ride.miles[stop.index]:.1f}",
              ", ".join(f"{name} ({kind})" for name, kind in near(day, stop.index, NEAR_STOP)[:4])]
             for stop in day.ride.stops()]
    if stops:
        lines += ["", table(["Stop", "Length", "Mile", "Near"], stops)]
    return "\n".join(lines)


def filled(fill):
    if fill.meters is None:
        return ". **Not filled:** the planned route does not pass both ends"
    checked = f". Photos with a place were {min(fill.photos):.0f} to {max(fill.photos):.0f} m from it, usually " \
              f"{np.median(fill.photos):.0f}" if fill.photos else ". No photo has a place to check it with"
    return f". Filled with {fill.meters / METERS_PER_MILE:.1f} miles of the planned route{checked}"


def near(day, index, meters):
    """Places near a record of the ride, closest first."""
    lat, lon = day.ride.lats[index], day.ride.lons[index]
    away = sorted((np.hypot((place[2] - lat) * METERS_PER_DEGREE, (place[3] - lon) * day.ride.across), *place[:2])
                  for place in day.places)
    return [(name, kind) for distance, name, kind in away if distance < meters]


def near_route(day):
    """The first time the ride comes close to each named place."""
    ride, line = day.ride, day.ride.line
    tenths = np.arange(0, ride.miles[-1], .1)
    miles = [point.mile for point in line]
    path = ride.flat(*(np.interp(tenths, miles, [getattr(point, side) for point in line]) for side in ("lat", "lon")))
    times = np.interp(tenths, ride.known[1], ride.known[0])
    spots = ride.flat(*np.array([place[2:] for place in day.places]).T)
    rows = []
    for spot, (name, kind, *_) in zip(spots, day.places):
        close = np.hypot(*(path - spot).T) < NEAR_ROUTE
        if close.any():
            at = int(close.argmax())
            about = "~" if ride.guessed_at(times[at]) else ""
            rows.append((float(tenths[at]), about + day.clock_time(times[at], "%H:%M"), f"{name} ({kind})"))
    return "## Places passed\n\n" + table(["Mile", "Time", "Place"], [(f"{mile:.1f}", *rest)
                                                                       for mile, *rest in sorted(rows)])


def planned_routes(day):
    lines = ["## Planned routes", ""]
    for path in day.planned:
        on_route, detours = day.ride.compare(path)
        away = ", ".join(f"{first:.1f} to {last:.1f}" for first, last in detours)
        lines.append(f"- {path.stem}: {on_route:.0%} of the ride followed it"
                     + (f". Away from it at miles {away}" if away else ""))
    return "\n".join(lines)


def hits(day):
    found = camera.impacts(day.of("gopro"), IMPACTS)
    if not found:
        return "## Hardest hits\n\nNo motion data."
    lines = []
    for hit in found:
        moves = moving(day, hit.clip)
        note = "" if not moves else ", moving" if moves[min(hit.second, len(moves) - 1)] else ", not moving"
        lines.append(f"- {hit.force:.1f} g in {hit.clip.name} at {hit.second // 60}:{hit.second % 60:02d}{note}")
    return ("## Hardest hits\n\nA crash is often above 10 g. A hit while not moving is usually someone handling the "
            "bike.\n\n" + "\n".join(lines))


def coverage(day):
    """How much of each hour was recorded, and by what."""
    timed = [source for source in day.clips + day.photos if source.start is not None]
    if not timed:
        return "## What was recorded when\n\nNothing has a time."
    hours, on_camera = {}, 0
    for clip in day.of("gopro"):
        on_camera += sum(moving(day, clip))
    for source in timed:
        hour = datetime.fromtimestamp(source.start, day.zone).replace(minute=0, second=0, microsecond=0)
        amounts = hours.setdefault(hour, dict.fromkeys((*KINDS, "photo"), 0))
        amounts[source.kind] += 1 if source.kind == "photo" else source.seconds / 60
    if day.ride:
        hour = datetime.fromtimestamp(day.ride.times[0], day.zone).replace(minute=0, second=0, microsecond=0)
        while hour.timestamp() < day.ride.times[-1]:
            hours.setdefault(hour, dict.fromkeys((*KINDS, "photo"), 0))
            hour += timedelta(hours=1)
    rows = [[hour.strftime("%m-%d %H:00"), miles_ridden(day, hour),
             *(f"{amounts[kind]:.0f}" if kind == "photo" else f"{amounts[kind]:.1f}" for kind in (*KINDS, "photo"))]
            for hour, amounts in sorted(hours.items())]
    lines = ["## What was recorded when", "",
             table(["Hour", "Miles", "GoPro min", "Drone min", "Phone min", "Photos"], rows)]
    if day.ride:
        lines += ["", f"Minutes on the GoPro while the bike moved: {on_camera / 60:.0f}"]
        unseen = [f"{day.clock_time(start, '%H:%M')} to {day.clock_time(end, '%H:%M')}"
                  for start, end in unseen_stretches(day.ride, timed)]
        lines += ["", "Nothing recorded for 20 minutes or more: " + (", ".join(unseen) or "never")]
    return "\n".join(lines)


def miles_ridden(day, hour):
    if not day.ride:
        return ""
    first, last = np.interp([hour.timestamp(), hour.timestamp() + 3600], *day.ride.known)
    return f"{last - first:.1f}"


def unseen_stretches(ride, timed):
    found, seen = [], float(ride.times[0])
    for start, end in [*((source.start, source.start + source.seconds) for source in in_order(timed)),
                       (float(ride.times[-1]), 0)]:
        start = min(start, float(ride.times[-1]))
        if start - seen >= UNSEEN:
            found.append((seen, start))
        seen = max(seen, end)
    return found


def timeline(day):
    rows = []
    for source in in_order(day.clips + day.photos):
        if source.start is None:
            continue
        moves = moving(day, source) if source.kind == "gopro" else []
        length = "" if source.kind == "photo" else f"{int(source.seconds) // 60}:{int(source.seconds) % 60:02d}"
        rows.append([day.clock_time(source.start, "%m-%d"), day.clock_time(source.start), day.mile(source.start),
                     source.kind, source.name, length, f"{np.mean(moves):.0%}" if moves else ""])
    return "## The day\n\n" + table(["Date", "Time", "Mile", "Source", "Name", "Length", "Moving"], rows)


def make_sheets(settings_path, every):
    """Contact sheets of the clips and photos, with the time and mile of each picture."""
    day = survey(settings_path)
    for kind in KINDS:
        jobs = [(clip, second) for clip in day.of(kind)
                for second in sheets.frame_times(clip, every if kind == "gopro" else DRONE_EVERY)]
        if jobs:
            labels = [label(day, clip.name, clip.start, second) for clip, second in jobs]
            frames = sheets.grab_all(jobs, day.folder / "frames")
            sheets.draw([([frame], text) for frame, text in zip(frames, labels)], kind, day.folder / "sheets")
    if day.photos:
        sheets.draw([([photo.path], label(day, photo.name, photo.start)) for photo in day.photos], "photos",
                    day.folder / "sheets")


def preview_clips(settings_path, moments):
    """A few frames from each moment, with its time, mile and speed, in the order given."""
    day, wanted = survey(settings_path), []
    for moment in moments:
        match = MOMENT.match(moment)
        if not match:
            raise SurveyError(f"{moment} is not a moment, like 448:24 or 448:1:30")
        clip, second = find_clip(day, match[1]), int(match[2] or 0) * 60 + float(match[3])
        if second >= clip.seconds:
            raise SurveyError(f"{moment}: {clip.name} lasts only {clip.seconds:.0f} seconds")
        wanted.append((clip, second))
    times = [sheets.preview_times(clip, second) for clip, second in wanted]
    frames = iter(sheets.grab_all([(clip, time) for (clip, _), group in zip(wanted, times) for time in group],
                                  day.folder / "frames"))
    sheets.draw([([next(frames) for _ in group], clip_label(day, *moment)) for moment, group in zip(wanted, times)],
                "clips", day.folder / "sheets", sheets.PREVIEWS)


def suggest_moments(settings_path):
    """Take in the answers so far, fill the places of rejected clips, and plan the next review."""
    day = survey(settings_path)
    if not day.ride:
        raise SurveyError("moments needs a ride file, to know when the bike was moving")
    timed = [clip for clip in day.of("gopro") if clip.start is not None]
    path, answers = day.folder / "moments.json", day.folder / "moments" / "review.json"
    log = moments.read(path)
    clips = {clip.path.name: clip for clip in timed}
    if gone := {moment["recording"] for moment in log} - set(clips):
        raise SurveyError(f"{path.name} has moments from recordings that are not here: {', '.join(sorted(gone))}")
    if answers.exists():
        try:
            moments.take_answers(log, json.loads(answers.read_text()))
        except json.JSONDecodeError as error:
            raise SurveyError(f"cannot read {answers}: {error}") from error
    log = moments.suggest(log, [(clip, moving(day, clip)) for clip in timed])
    moments.save(path, log)

    def where(moment):
        start = clips[moment["recording"]].start + moment["start"]
        return "  ".join(filter(None, [day.clock_time(start, "%H:%M"), day.mile(start, "mi ")]))

    (day.folder / "moments-plan.json").write_text(json.dumps(moments.plan(log, clips, where), indent=2) + "\n")
    unseen = [moment for moment in log if not moment["checked"] and moment["status"] != "rejected"]
    unseen.sort(key=lambda moment: clips[moment["recording"]].start + moment["start"])
    times = [sheets.preview_times(clips[moment["recording"]], moment["start"]) for moment in unseen]
    frames = iter(sheets.grab_all([(clips[moment["recording"]], time) for moment, group in zip(unseen, times)
                                   for time in group], day.folder / "frames"))
    sheets.draw([([next(frames) for _ in group], f"{moment['id']}  {where(moment)}  {moment['title']}")
                 for moment, group in zip(unseen, times)], "moments", day.folder / "sheets", sheets.PREVIEWS)
    counts = {status: sum(moment["status"] == status for moment in log) for status in moments.STATUSES}
    print(f"{counts['proposed']} to review, {counts['kept']} kept, {counts['rejected']} rejected, "
          f"{sum(moment['crash'] for moment in log)} suspected crashes")


def check_outline(settings_path):
    """Compare the outline with the day, and write it as a page to approve."""
    day = survey(settings_path)
    if not day.ride:
        raise SurveyError("outline needs a ride file, to know what was recorded where")
    plan = outline.read(day.folder / "outline.json", float(day.ride.miles[-1]))
    page = outline.page(plan, recorded(day))
    (day.folder / "outline.md").write_text(page)
    print(page)


def recorded(day):
    """Every usable second of video, every photo, and the moments that matter, with where each one was."""
    found = []
    for clip in day.clips:
        if clip.start is not None:
            times = clip.start + np.arange(int(clip.seconds)) + .5
            if clip.kind == "gopro":
                times = times[moving(day, clip)]
            found.append(outline.Source(clip.kind, clip.name, [spot(day, time) for time in times]))
    found += [outline.Source("photo", photo.name, [spot(day, photo.start)])
              for photo in day.photos if photo.start is not None]
    starts = {clip.path.name: clip.start for clip in day.clips}
    for moment in moments.read(day.folder / "moments.json"):
        if starts.get(moment["recording"]) is None or moment["status"] == "rejected":
            continue
        place = [spot(day, starts[moment["recording"]] + moment["start"])]
        if moment["status"] == "kept":
            found.append(outline.Source("kept", moment["id"], place))
        if moment["crash"]:
            name = f"{Path(moment['recording']).stem} at {outline.clock(moment['start'])}"
            found.append(outline.Source("crash", name, place))
    return found


def spot(day, time):
    """The mile, or before or after the ride. Nothing where the ride was not recorded."""
    mile = day.ride.mile_at(time)
    if mile is not None:
        return mile
    return "before" if time < day.ride.times[0] else "after" if time > day.ride.times[-1] else None


def find_clip(day, name):
    """By its whole name, its end, or a part between underscores, such as a drone clip's number."""
    found = [clip for clip in day.clips if clip.name.endswith(name) or name in clip.name.split("_")]
    if not found:
        raise SurveyError(f"no clip is called {name}")
    if len(found) > 1:
        raise SurveyError(f"{name} could be {', '.join(clip.name for clip in found)}")
    return found[0]


def clip_label(day, clip, second):
    text = label(day, clip.name, clip.start, second)
    if not day.ride or clip.start is None:
        return text
    start = clip.start + second
    if day.ride.mile_at(start) is None or day.ride.guessed_at(start):
        return text
    speed = day.ride.speed_over(start, start + sheets.PREVIEW[-1])
    return f"{text}  {speed * 3600 / METERS_PER_MILE:.0f} mph"


def label(day, name, start, second=None):
    """A short name, the place in the clip, the time and the mile."""
    parts = [re.sub(r"^(IMG_|dji_fly_\d{8}_)", "", name)[:14]]
    if second is not None:
        parts.append(f"{int(second) // 60}:{int(second) % 60:02d}")
    if start is not None:
        parts += [day.clock_time(start + (second or 0), "%H:%M"), day.mile(start + (second or 0), "mi ")]
    return "  ".join(part for part in parts if part)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("measure", "sheets", "clips", "moments", "outline"))
    parser.add_argument("settings", type=Path)
    parser.add_argument("moments", nargs="*", help="for clips: a clip and where to start, like 448:24 or 448:1:30")
    parser.add_argument("--every", type=int, default=10, help="seconds between GoPro frames; 10 unless given")
    given = parser.parse_args()
    if given.every < 1:
        parser.error("--every must be at least 1")
    if bool(given.moments) != (given.command == "clips"):
        parser.error("clips needs moments, like 448:24" if given.command == "clips" else "moments are only for clips")
    if given.command == "clips":
        preview_clips(given.settings, given.moments)
    elif given.command == "moments":
        suggest_moments(given.settings)
    elif given.command == "outline":
        check_outline(given.settings)
    elif given.command == "measure":
        measure(given.settings)
    else:
        make_sheets(given.settings, given.every)


if __name__ == "__main__":
    try:
        main()
    except SurveyError as error:
        sys.exit(f"error: {error}")
