# storyboard-prep

Makes the small video files that [storyboard-viewer](../storyboard-viewer/README.md) plays. Needs Python 3 and ffmpeg on a Mac.

```sh
python3 storyboard_prep.py plan.json storyboard-folder
```

The plan lists the shots in order. Source paths are relative to the plan file:

```json
{
  "title": "A ride",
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

- `frames` is the length at 23.976 frames a second. Every choice for a shot is made exactly that long, so swapping one never moves the rest.
- `kind` is `gopro`, `drone`, `phone`, `photo`, `card` or `map`. A `photo` fills the screen. A `card` shows the whole picture, for upright photos.
- Photos must be JPEG or PNG.
- Running it again makes only the clips whose settings changed. `review.json` is never touched.
- Clips no longer used stay in `media/`. The folder can be deleted and made again, but keep `review.json`.
