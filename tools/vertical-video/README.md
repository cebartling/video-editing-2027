# vertical-video

Makes the upright 1080x1920 video for Reels, from a shot list, a finished song and finished maps. It crops the clips, zooms the photos, adds the words, and joins everything with dissolves.

Needs [uv](https://docs.astral.sh/uv/) and ffmpeg on a Mac. The ffmpeg must have `zscale` if any phone clips are HDR.

```sh
uv run vertical_video.py sheet vertical.json sheet.jpg    # three frames of every shot: check crops and words
uv run vertical_video.py cover vertical.json cover.jpg
uv run vertical_video.py video vertical.json video.mp4    # about a minute for a 90-second video
```

**Keep the settings with the ride, not in this repository.** They can show where and when you rode.

- `video` and `cover` replace a file that is already there. Sources are only read.
- Each finished shot is kept in a folder beside the settings, such as `vertical-segments/`. After a change, only the changed shots are made again. The folder takes 2 to 3 GB for a 90-second video, and can be deleted and made again.

## Settings

Paths are relative to the settings file.

```json
{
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

### Lengths

- `beats` is a list of seconds in the song where a cut may land. They can be every beat, or every second beat. The first is where the video starts. It can also be the name of the JSON file that [song-edit](../song-edit/README.md) writes beside a mix, such as `"mix.json"`, which lists every beat.
- A shot's `beats` is how many of those steps it lasts. Use `seconds` where the music has no steady beat. Beats cannot follow seconds.
- The last shot can leave out its length. It then runs to the end of the song.
- The picture and the song fade out over the last 1.2 seconds.

The song is not edited here. Cut and mix it first, with [song-edit](../song-edit/README.md).

### Shots

| Kind | Shown as |
|---|---|
| `gopro` | A clip at normal speed |
| `drone`, `phone` | A clip with every frame used once, so 30 frames a second plays at 80% speed |
| `photo` | Fills the screen, with a slow zoom |
| `card` | The whole photo with a white border, over a `backdrop` photo |
| `map` | An upright video from [maps](../maps/README.md#upright-maps), used as it is |

- `start` is seconds into the clip.
- `center` is where the crop looks: 0 is the left edge, 1 is the right, and 0.5 is usual. To follow someone in a clip, give seconds into the shot and centers: `[[0, 0.4], [2, 0.55]]`.
- `zoom` is `in` or `out`, for photos and cards.
- `backdrop_center` is like `center`, for the photo behind a card.
- Make a map as long as its shot. It holds its last picture through the dissolves, which add up to half a second.

### Words

- `caption` can have several lines, with `\n` between them. Words that are too wide stop the program.
- `style` is `plain` (the default), `quote` for a lower position over a darkened bottom, or `heading` for a large yellow first line, such as the day.
- `top` moves a caption, in pixels from the top of the picture. Use it to keep words off a face.
- `title` is shown on the first shot. Each line can have a `color` of `white` or `yellow`, a `font` of `heading` or `label`, and `left` to line it up on the left instead of the middle.
- `cover` uses the same title, unless it has its own `title`.

## Code

| File | Holds |
|---|---|
| `vertical_video.py` | The settings, lengths, crops, joining and commands |
| `pictures.py` | Photos, cards and words |

The colors, fonts and shadows come from [`drawing.py`](../maps/drawing.py) in the maps tool, so words look the same on both.

`just test` runs the tests.
