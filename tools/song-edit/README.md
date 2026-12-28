# song-edit

Finds the beats of a song, and cuts and joins songs into one soundtrack for a ride video. It also works out where every beat lands, so cuts can fall on them.

Needs [uv](https://docs.astral.sh/uv/) and ffmpeg on a Mac.

```sh
uv run song_edit.py shape song.mp3                      # how loud it is as it goes, and where it really ends
uv run song_edit.py beats song.mp3 75 song-beats.json   # every beat; 75 is a rough tempo
uv run song_edit.py joins song.mp3 song-beats.json 25 65   # where 25 to 65 seconds can be left out
uv run song_edit.py mix music.json mix.wav              # also writes mix.json, with the beats of the mix
```

**The creator chooses the music and approves it by ear.** The tool only measures. It cannot tell whether a join sounds right.

**Keep songs and settings with the ride, not in this repository.** Only use music licensed for where the video will be posted, and keep its credit.

`beats` and `mix` replace files that are already there. Songs are only read.

## Finding beats

`beats` follows a tempo that drifts, as in music played by hand. Then it prints how far to trust the result:

- **How many beats a second, stiffer search agrees on.** Close to 100% is good.
- **How much more strongly sound starts on a beat than halfway between two.** A low number may mean the tempo is wrong, often by half or double.
- **Chord changes and bass, in groups of 3 and 4.** A group with one clear peak suggests where bars start. Chords can change half a beat early, so listen before relying on it.

`joins` compares the harmony and level around pairs of beats. A match of 1 is identical. Prefer a jump of whole bars, such as a multiple of 4 beats.

## Mixing

Paths are relative to the settings file.

```json
{
  "songs": [
    { "file": "one.mp3", "beats": "one-beats.json", "jumps": [["beat 168", "beat 148"]], "end": "beat 208" },
    { "file": "two.mp3", "beats": { "bpm": 155, "first": 1.36 }, "start": "beat 16", "loudness": -14 }
  ]
}
```

Each song's `start` lands exactly where the song before it ends. A place in a song is seconds, such as `98.5`, or a beat, such as `"beat 16"`. Beats are counted from 0, always in the original song.

| Setting | Meaning | Usually |
|---|---|---|
| `beats` | A file from `beats`, or a steady tempo and the time of the first beat | None |
| `start`, `end` | The part to use | The whole song |
| `jumps` | Pairs of places: leave here, land there. Jump ahead to leave a section out, or back to repeat it | None |
| `lead_in` | Seconds heard before `start`, over the end of the song before | 0.06 |
| `fade_in` | Seconds to reach full volume | The lead-in |
| `tail` | Seconds the song plays on after `end`, under the next one | 1.6, or 0 for the last song |
| `fade_out` | Length of the fade, which finishes when the tail does | The tail |
| `loudness` | How loud this song's part is, in LUFS. A higher number, such as -14, is louder | -15 |
| `levels` | Changes in volume along the way: pairs of seconds after `start` and dB, such as `[[14, 9], [19, 0]]` | None |

- `loudness` beside `songs` sets the whole mix, which is -15 LUFS otherwise. Peaks that are too high are held back.
- For a song that stops just before the next one, use `"tail": 0` and a short `fade_out`.
- Jumps are made just before the beat, so the beat keeps its attack. If the section is an exact copy, as in music made from loops, the waves are lined up too.

`mix.json` holds the length, every beat, and where each song plays. [vertical-video](../vertical-video/README.md) can read its beats.

## Code

| File | Holds |
|---|---|
| `song_edit.py` | The commands |
| `beats.py` | Finding beats, bars and joins |
| `mix.py` | Cutting and joining songs |
| `audio.py` | Reading, measuring and writing sound |

`just test` runs the tests.
