# ride-video

Makes the widescreen video for YouTube and the upright one for Reels, from a shot list, a finished song and finished maps. It crops the clips, zooms the photos, adds the words, and joins everything with dissolves.

Needs [uv](https://docs.astral.sh/uv/) and ffmpeg on a Mac. The ffmpeg must have `zscale` if any phone clips are HDR.

```sh
uv run ride_video.py sheet wide.json sheet.jpg                 # three frames of every shot: check crops and words
uv run follow.py vertical.json ridge                           # follow a red helmet through the shot called ridge
uv run ride_video.py cover vertical.json cover.jpg
uv run ride_video.py video wide.json preview.mp4               # takes about half as long as the video lasts
uv run ride_video.py video wide.json final.mp4 --width 3840    # 4K
uv run check.py wide.json final.mp4 preview.mp4                # look for faults
```

**Keep the settings with the ride, not in this repository.** They can show where and when you rode.

- `video` and `cover` replace a file that is already there. Sources are only read.
- Each finished shot is kept in a folder beside the settings, such as `vertical-segments/`. After a change, only the changed shots are made again. 4K shots have their own folder, such as `wide-segments-3840/`. The folder can be deleted and made again. Allow about 1.4 GB for each minute at 1080p, and four times as much in 4K.
- Render 4K with nothing else running, after the preview is right.
- Long videos are joined at least 12 shots at a time, because ffmpeg runs out of memory with every shot open. A part only ends at a plain cut, so a long run of dissolves is joined in one go.

## Settings

Paths are relative to the settings file.

```json
{
  "layout": "tall",
  "music": { "file": "song.wav", "beats": [0, 1.43, 2.86, 4.3] },
  "title": [
    { "text": "A LONG RIDE", "size": 190, "top": 250 },
    { "text": "May 1, 2026", "size": 52, "top": 450, "font": "label", "color": "yellow" }
  ],
  "cover": { "source": "photos/ridge.jpg", "center": 0.6 },
  "shots": [
    { "id": "start", "kind": "gopro", "source": "clip.MP4", "start": 12.5, "center": 0.4, "beats": 2 },
    { "id": "map", "kind": "map", "source": "map.mp4", "beats": 1 },
    { "id": "ridge", "kind": "photo", "source": "photos/ridge.jpg", "caption": "The ridge" }
  ]
}
```

### Layout

| | `tall` (the default) | `wide` |
|---|---|---|
| Size | 1080x1920 | 1920x1080, or 3840x2160 with `--width 3840` |
| File | H.264 | 10-bit HEVC |
| Fades | Out over 1.2 seconds | In over 0.8 seconds, out over 1.5 |
| Captions | Large, in the middle | At the top left, or beside a card |

### Lengths

- `beats` is a list of seconds in the song where a cut may land. They can be every beat, or every second beat. The first is where the video starts. It can also be the name of the JSON file that [song-edit](../song-edit/README.md) writes beside a mix, such as `"mix.json"`, which lists every beat.
- A shot's `beats` is how many of those steps it lasts. Use `seconds` where the music has no steady beat. Beats cannot follow seconds.
- The last shot can leave out its length. It then runs to the end of the song.
- The song fades out with the picture.
- `"dissolve": false` cuts straight to a shot from the one before. Use it for a sudden moment.

The song is not edited here. Cut and mix it first, with [song-edit](../song-edit/README.md).

### Shots

| Kind | Shown as |
|---|---|
| `gopro` | A clip at normal speed |
| `drone`, `phone` | A clip with every frame used once, so 30 frames a second plays at 80% speed |
| `photo` | Fills the screen, with a slow zoom |
| `card` | The whole photo with a white border, over a `backdrop` photo |
| `map` | A video from [maps](../maps/README.md), used as it is. It must be exactly the size of the finished video |

- `start` is seconds into the clip.
- `center` is where the crop looks: 0 is the left edge, 1 is the right, and 0.5 is usual. To follow someone in a clip, give seconds into the shot and centers: `[[0, 0.4], [2, 0.55]]`. [`follow.py`](#following-a-rider) can find them.
- `middle` is the same from top to bottom.
- `show` is how much of the largest possible crop to show, from 0 to 1. Use it with `center` and `middle` to come closer, or to hide a helmet visor at the edge. It is 1, except for widescreen photos, where it is 0.97.
- `zoom` is `in` or `out`, for photos and cards.
- `"blur": true` blurs and darkens the photo behind a card.
- `backdrop_center` is like `center`, for the photo behind a card.
- `{width}` in a source becomes the width of the video. With `"source": "maps/route-{width}.mp4"`, the preview and the 4K video each find their own map.
- Make a map as long as its shot. It holds its last picture through the dissolves, which add up to half a second.

### Words

- `caption` can have several lines, with `\n` between them. Words that are too wide stop the program.
- `style` is `plain` (the default) or one of these. Upright: `quote` for a lower position over a darkened bottom, or `heading` for a large yellow first line, such as the day. Widescreen: `shaded` to darken the top of a bright picture.
- `top` moves a caption, in pixels from the top of the picture. Use it to keep words off a face.
- `title` is shown on the first shot. Any shot can have its own `title` instead. Each line can have a `color` of `white` or `yellow`, a `font` of `heading` or `label`, and `left` to line it up on the left instead of the middle. In a widescreen title, a first line on the left gets an orange line under it.
- `cover` uses the same title, unless it has its own `title`.

### The grade and the elevation chart

Widescreen clips can show how steep the trail is. First make the ride's profile with [maps](../maps/README.md#the-grade-and-heights-of-a-ride), and name it at the top of the settings:

```json
"profile": "profile.json"
```

Then give a shot these two settings:

```json
{ "id": "climb", "kind": "gopro", "source": "clip.MP4", "start": 12.5, "miles": [3.68, 3.7], "gauge": "grade" }
```

- `gauge` is `grade` for a small box at the lower left, or `chart` for the elevation of the whole ride across the bottom. The chart shows the mile, the height and the grade too.
- `miles` are where the ride is when the shot starts and ends. Find them from the time of the clip and the bike computer's file.
- The numbers change once a second, so they can be read.
- Leave the gauge out when the time of a clip is a guess, because the grade would be wrong.
- Captions stay at the top left, so both fit.

## Following a rider

An upright crop shows less than a third of a widescreen clip, so a rider soon leaves it. `follow.py` finds a red helmet in every frame of a shot, and prints a `center` that moves smoothly with it:

```
"center": [[0.0, 0.5226], [0.25, 0.5267], [0.501, 0.53]],
found the helmet in 100% of the frames, at most 1.0% of the picture from this path
```

1. Give the shot its `start` and length first, because only that part is searched.
2. Paste the `center` into the shot. The settings are not changed for you.
3. Look at the crop with `sheet`. If you change the start or length, run it again.

- **It only knows red.** It was made for drone shots with one red helmet in front of green and gray. Anything else that is red can fool it, such as rocks, a jersey or a car. Phone clips in HDR may look too pale.
- It ignores the lowest 30% of the picture, and stays with the helmet it found first.
- It stops if fewer than half of the frames show a helmet. Then write the `center` by hand.
- The path is one gentle curve, so it suits shots of a few seconds. A large distance in the last line means that the rider moved in a way it could not follow.

## Checks

`check.py` prints the loudness, then lists what it finds:

- a length that is not the planned one
- black anywhere but the fades
- a clip that stands still
- with a preview, a different sound or a frame that looks different

It cannot tell whether a video is good. Watch it as well.

## Code

| File | Holds |
|---|---|
| `ride_video.py` | The settings, lengths, crops, joining and commands |
| `layouts.py` | What differs between widescreen and upright |
| `pictures.py` | Photos, cards and words |
| `gauge.py` | The grade and the elevation chart |
| `follow.py` | Following a red helmet |
| `check.py` | The checks |

The colors, fonts and shadows come from [`drawing.py`](../maps/drawing.py) in the maps tool, so words look the same on both.

`just test` runs the tests.
