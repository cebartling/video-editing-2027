# storyboard-prep

Makes the small video files that [storyboard-viewer](../storyboard-viewer/README.md) plays. Needs [uv](https://docs.astral.sh/uv/) and ffmpeg on a Mac.

```sh
uv run storyboard_prep.py plan.json storyboard-folder
```

The plan lists the shots in order. Source paths are relative to the plan file:

```json
{
  "title": "A ride",
  "music": "../song.wav",
  "shots": [
    {
      "id": "overlook",
      "part": "The valley",
      "why": "First sight of the valley",
      "caption": "",
      "frames": 137,
      "clip": { "id": "planned", "title": "The rider and the valley", "kind": "gopro", "source": "../clip.MP4", "start": 37 },
      "alternatives": [
        { "id": "overlook-photo", "title": "The long view", "kind": "photo", "source": "../photo.jpg" }
      ]
    }
  ]
}
```

- `frames` is the length at 23.976 frames a second, at least 12. Every choice for a shot is made the same length, so swapping one never moves the rest.
- Clips get 6 extra frames at each end that meets another shot, for a 12-frame dissolve centered on the cut. The source needs that much more footage. A clip that starts in the first 6 frames of its source plays slightly late.
- `music` is optional. It starts with the first shot, and is cut off if it is longer than the video.
- `kind` is `gopro`, `drone`, `phone`, `photo`, `card` or `map`. A `photo` fills the screen. A `card` shows the whole picture, for upright photos.
- Photos must be JPEG or PNG.
- Running it again makes only the clips whose settings changed. `review.json` is never touched.
- Clips no longer used stay in `media/`. The folder can be deleted and made again, but keep `review.json`.

## Rough maps

A clip with `map` instead of `source` is drawn from GPX files, so a storyboard can show a map before the real one is made:

```json
{
  "id": "planned", "title": "Along the rim", "kind": "map",
  "map": {
    "route": ["day5.gpx"],
    "earlier": ["day4.gpx"],
    "dot": [[1, 0], [3, 3.8], [5, 3.8], [8, 11]],
    "callouts": [
      { "title": "Across the canyon", "source": "../photo.jpg", "mile": 3.8, "from": 3, "to": 5 }
    ]
  }
}
```

- `route` turns orange as the dot rides it. Several files are joined into one line, such as every day of a trip.
- `earlier` is optional, and is drawn faded.
- `dot` says where the dot is: at this second of the shot, at this mile. Between two pairs it moves steadily. Repeat a mile to make it wait. Without `dot`, it rides the whole route during the shot.
- `callouts` are optional. `from` and `to` are seconds into the shot. `source` can be a photo or a video, or left out to show only words. A video shows one still frame, taken at `start` seconds.
- The view does not move. It fits the miles the dot rides, plus all of `earlier`, so leave `earlier` out of a close-up.
- Miles are measured along the GPX files, so they can differ a little from the bike computer.

There is no relief, place names or camera movement. Those wait for the real map.
