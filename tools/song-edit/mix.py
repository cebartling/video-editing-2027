"""Join parts of songs into one soundtrack, and work out where every beat ends up."""
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

import audio
from audio import RATE, SongError

LOUDNESS = -15
KEYS = {"file", "beats", "start", "end", "jumps", "lead_in", "fade_in", "tail", "fade_out", "loudness", "levels"}
LEAD_IN = .06  # a song that starts on a beat starts this much sooner, so the beat keeps its attack
TAIL = 1.6  # how long a song plays on, fading, under the next one
CLICK = .05  # the shortest fade, which only prevents a click
EARLY = .05  # a jump is made this long before the beat
CROSSFADE = .05
SEARCH = .03  # how far a jump may move to line the two waves up
COMPARED = .35  # the sound compared on each side of a jump
TRUE_COPY = .8  # songs made from loops match at 1.0; songs played by hand reached 0.5 at most
SHORTEST = .2
PAD = .5  # silence around a song, so parts near its ends can be read


@dataclass
class Part:
    """One song, edited. Beats are counted from the start of the sound."""
    name: str
    sound: np.ndarray
    lead: float  # seconds of sound before the start
    length: float  # from the start to the end, without the lead and tail
    beats: list


def song_beats(settings, folder, name, seconds):
    beats = settings.get("beats")
    if not beats:
        return None
    if isinstance(beats, dict):
        if set(beats) != {"bpm", "first"}:
            raise SongError(f"{name}: steady beats need bpm and first")
        return np.arange(beats["first"], seconds, 60 / beats["bpm"])
    path = folder / beats
    if not path.is_file():
        raise SongError(f"{name}: {beats} not found")
    return np.array(json.loads(path.read_text())["beats"])


def place(value, beats, seconds, name):
    """Seconds into the song, from a number or from "beat 12"."""
    if isinstance(value, str):
        word, _, number = value.partition(" ")
        if word != "beat" or not number.isdigit():
            raise SongError(f'{name}: "{value}" is not a place; use seconds or "beat 12"')
        if beats is None:
            raise SongError(f"{name}: {value} needs beats")
        if int(number) >= len(beats):
            raise SongError(f"{name}: {value} is not in the song, which has {len(beats)} beats")
        return float(beats[int(number)])
    if value > seconds:
        raise SongError(f"{name}: {value} seconds is after the song, which lasts {seconds:.1f}")
    return float(value)


def edit(settings, folder, last):
    """Cut one song to the part that is used, with its jumps, fades and levels."""
    name = Path(settings["file"]).name
    if unknown := set(settings) - KEYS:
        raise SongError(f"{name}: unknown setting: {', '.join(sorted(unknown))}")
    song = audio.read(folder / settings["file"])
    seconds = len(song) / RATE
    beats = song_beats(settings, folder, name, seconds)

    def at(value):
        return place(value, beats, seconds, name)
    start, end = at(settings.get("start", 0)), at(settings.get("end", seconds))
    jumps = [(at(leave), at(to)) for leave, to in settings.get("jumps", [])]
    starts, ends = [start, *(to for _, to in jumps)], [*(leave for leave, _ in jumps), end]
    for first, until in zip(starts, ends):
        if until - first < SHORTEST:
            raise SongError(f"{name}: nothing is left between {first:.2f} and {until:.2f} seconds")

    lead = min(settings.get("lead_in", LEAD_IN), start)
    tail = min(settings.get("tail", 0 if last else TAIL), seconds - end)
    song = np.pad(song, ((round(PAD * RATE),) * 2, (0, 0)))
    sound, kept = cut(song, starts, ends, lead, tail)
    placed = [] if beats is None else [float(beat - first + begun) for first, until, begun in kept
                                       for beat in beats if first - .001 <= beat < until - .001]
    length = kept[-1][2] + kept[-1][1] - kept[-1][0] - lead

    body = sound[round(lead * RATE):round((lead + length) * RATE)]
    measured = audio.loudness(body)
    if not measured > -60:
        raise SongError(f"{name}: too quiet to measure")
    sound = audio.change(sound, settings.get("loudness", LOUDNESS) - measured)
    clock = np.arange(len(sound)) / RATE
    if levels := settings.get("levels"):
        sound = audio.change(sound, np.interp(clock - lead, *zip(*levels))[:, None])
    # Starting at the very top of a song needs no fade.
    fade_in = settings.get("fade_in", lead)
    if fade_in:
        sound = sound * np.interp(clock, [0, fade_in], [0, 1])[:, None]
    fade_out = max(settings.get("fade_out", tail), CLICK)
    falling = np.clip((clock - clock[-1] + fade_out) / fade_out, 0, 1)
    return Part(name, sound * np.cos(falling * np.pi / 2)[:, None], lead, length, placed)


def cut(song, starts, ends, lead, tail):
    """The sections joined, and for each one its start and end in the song and where its start landed."""
    sound = song[round((PAD + starts[0] - lead) * RATE):round((PAD + ends[0]) * RATE)]
    kept, landed = [(starts[0], ends[0], lead)], lead
    fade = round(CROSSFADE * RATE)
    rise = np.sin(np.linspace(0, np.pi / 2, fade))[:, None]
    for index in range(1, len(starts)):
        landed += ends[index - 1] - starts[index - 1]
        leave = round((PAD + ends[index - 1] - EARLY) * RATE)
        to = line_up(song, leave, round((PAD + starts[index] - EARLY) * RATE))
        moved = to / RATE - (PAD + starts[index] - EARLY)
        until = round((PAD + ends[index] + (tail if index == len(starts) - 1 else 0)) * RATE)
        before = sound[:len(sound) - round(EARLY * RATE)]
        join = before[-fade:] * rise[::-1] + song[to - fade:to] * rise
        sound = np.concatenate([before[:-fade], join, song[to:until]])
        landed -= moved
        kept.append((starts[index], ends[index], landed))
    if len(starts) == 1:
        sound = song[round((PAD + starts[0] - lead) * RATE):round((PAD + ends[0] + tail) * RATE)]
    return sound, kept


def line_up(song, leave, to):
    """Where a repeat is a true copy, move the landing point by up to 30 ms so the waves meet exactly.

    Music played by hand never matches that closely. A best match would then be chance, so the beat decides.
    """
    mono, around = song.mean(1), round(COMPARED * RATE)
    furthest = round(SEARCH * RATE)
    wanted = mono[leave - around:leave + around]

    def match(shift):
        there = mono[to + shift - around:to + shift + around]
        return float(wanted @ there) / (np.linalg.norm(wanted) * np.linalg.norm(there) + 1e-9)
    shift = max(range(-furthest, furthest + 1), key=lambda shift: (round(match(shift), 6), -abs(shift)))
    return to + shift if match(shift) > TRUE_COPY else to


def make_mix(settings_path, out):
    """Write the soundtrack, and beside it a JSON file with its beats and where each song plays."""
    settings_path, out = Path(settings_path), Path(out)
    if not settings_path.is_file():
        raise SongError(f"{settings_path} not found")
    try:
        settings = json.loads(settings_path.read_text())
    except json.JSONDecodeError as error:
        raise SongError(f"{settings_path.name} is not valid JSON: {error}") from error
    songs = settings.get("songs")
    if not songs:
        raise SongError(f"{settings_path.name}: songs is missing")
    for number, song in enumerate(songs, 1):
        if "file" not in song:
            raise SongError(f"song {number}: file is missing")
    parts = [edit(song, settings_path.parent, last=number == len(songs) - 1) for number, song in enumerate(songs)]

    starts = [parts[0].lead]
    for part in parts:
        starts.append(starts[-1] + part.length)
    for part, start in zip(parts, starts):
        if part.lead > start + 1e-6:
            raise SongError(f"{part.name}: its lead-in is longer than everything before it")
    last = parts[-1]
    total = np.zeros((round((starts[-2] - last.lead) * RATE) + len(last.sound), 2))
    for part, start in zip(parts, starts):
        first = round((start - part.lead) * RATE)
        sound = part.sound[:len(total) - first]
        total[first:first + len(sound)] += sound
    total = audio.change(total, settings.get("loudness", LOUDNESS) - audio.loudness(total))
    total = audio.limit(total)

    beats = [round(start - part.lead + beat, 4) for part, start in zip(parts, starts) for beat in part.beats]
    notes = {"length": round(len(total) / RATE, 4), "beats": beats, "songs": [
        {"file": part.name, "from": round(start, 4), "to": round(start + part.length, 4)}
        for part, start in zip(parts, starts)]}
    audio.write(out, total)
    out.with_suffix(".json").write_text(json.dumps(notes) + "\n")
    return notes, total
