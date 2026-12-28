# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy"]
# ///
"""Find the beats of a song, and cut and join songs into one soundtrack.

usage: song_edit.py shape SONG...                        how loud each song is as it goes, and where it really ends
       song_edit.py beats SONG BPM BEATS.json            every beat; BPM is a rough tempo
       song_edit.py joins SONG BEATS.json SHORTEST LONGEST
                                                         where that many seconds can be left out
       song_edit.py mix SETTINGS OUT.wav                 also writes OUT.json, with the beats of the mix

SETTINGS is a JSON file kept with the ride. Songs are only read.
"""
import json
import sys
from pathlib import Path

import audio
import beats
from audio import RATE, SongError
from mix import make_mix


def number(text):
    try:
        return float(text)
    except ValueError as error:
        raise SongError(f"{text} is not a number") from error


def levels(sound, start, end, step, rate=RATE):
    count = round((end - start) / step)
    parts = [max(start + index * step, 0) for index in range(count)]
    return " ".join(f"{audio.level(sound[int(a * rate):int((a + step) * rate)]):.0f}" for a in parts)


def show_shape(*songs):
    for song in songs:
        sound = audio.read(song)
        seconds = len(sound) / RATE
        heard = [index / 4 for index in range(int(seconds * 4))
                 if audio.level(sound[index * RATE // 4:(index + 1) * RATE // 4]) > -40]
        ends = f"last sound at {heard[-1] + .25:.1f}" if heard else "silent"
        print(f"{Path(song).name}: {seconds:.1f} s, {ends}, {audio.loudness(sound)} LUFS")
        print(f"  dB every 4 s: {levels(sound, 0, seconds, 4)}")
        print(f"  dB every half second of the last 12: {levels(sound, max(seconds - 12, 0), seconds, .5)}")


def find_beats(song, bpm, out):
    times, lines = beats.report(audio.read(song, 1, beats.RATE)[:, 0], number(bpm))
    Path(out).write_text(json.dumps({"beats": [round(float(time), 4) for time in times]}) + "\n")
    print("\n".join(lines))


def find_joins(song, beats_file, shortest, longest):
    path = Path(beats_file)
    if not path.is_file():
        raise SongError(f"{path.name} not found")
    times = json.loads(path.read_text())["beats"]
    found = beats.joins(audio.read(song, 1, beats.RATE)[:, 0], times, number(shortest), number(longest))
    if not found:
        raise SongError(f"no two beats are {shortest} to {longest} seconds apart")
    print("match  leave at             land at              leaves out")
    for join in found:
        leave, to = (f"beat {beat} ({times[beat]:.1f} s)" for beat in (join.leave, join.to))
        print(f"{join.score:.3f}  {leave:20} {to:20} {join.removed:.1f} s, {join.to - join.leave} beats")


def mix_songs(settings, out):
    notes, sound = make_mix(settings, out)
    for song in notes["songs"]:
        around = levels(sound, song["from"] - 2, song["from"], 1), levels(sound, song["from"], song["from"] + 2, 1)
        print(f"{song['from']:7.2f} to {song['to']:7.2f}  {song['file']}"
              + (f", dB each second: {around[0]} | {around[1]}" if song["from"] > 2 else ""))
    print(f"{out}: {notes['length']:.2f} s, {audio.loudness(sound)} LUFS, {len(notes['beats'])} beats")


COMMANDS = {"shape": (show_shape, None), "beats": (find_beats, 3), "joins": (find_joins, 4), "mix": (mix_songs, 2)}

if __name__ == "__main__":
    command, count = COMMANDS.get(sys.argv[1] if len(sys.argv) > 1 else "", (None, 0))
    arguments = sys.argv[2:]
    if not command or not arguments or count not in (None, len(arguments)):
        sys.exit(__doc__)
    try:
        command(*arguments)
    except SongError as error:
        sys.exit(f"error: {error}")
