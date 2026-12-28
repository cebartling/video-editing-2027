# storyboard-viewer

A Mac app for reviewing a storyboard before the video is made. It plays the shots in order, like the finished video, and records which ones you like.

![The Storyboard Viewer window: the video, the playback and rating buttons below it, and a strip of shots colored by rating](documentation/images/storyboard-viewer-001.jpg)

```sh
just open /full/path/to/storyboard-folder
```

The folder comes from [storyboard-prep](../storyboard-prep/README.md). You can also open one with **File > Open Storyboard**. If the folder is on an external drive, macOS asks once for permission to read it. After rebuilding the app, it may ask again.

## Keys

| Key | Does |
|---|---|
| Left, Right (or Up, Down) | Previous or next shot. It plays at the speed you were using |
| G, B | Like or don't like. Press again to clear. D also means don't like |
| L, J | Play forward or backward. Press again for 2× and 4× |
| Shift+L, Shift+J | Play forward or backward at half speed |
| K | Pause, or carry on |
| Comma, Period | Back or forward one frame |
| Shift+Left, Shift+Right | One second |
| Space | Play everything from just before this shot, or go back to repeating one shot |
| 1 to 9 | Use this clip or photo for the shot |

The speed and rating keys are the same as in the [footage marker](../footage-marker/README.md). There are buttons for them too, just above the strip of shots.

Playing everything has the dissolves, and the music if the storyboard has any. The music is only heard at normal speed. Otherwise the current shot repeats without either, and its alternatives, reasons and note appear. Press Return to finish a note.

## What it writes

Only `review.json`, in the storyboard folder, after every answer:

```json
{
  "shots": {
    "overlook": {
      "chosen": "overlook-photo",
      "note": "Hold it longer",
      "opinions": {
        "overlook-photo": { "verdict": "like" },
        "planned": { "verdict": "dislike", "reason": "too similar" }
      }
    }
  }
}
```

`chosen` is missing when the planned clip is kept. A damaged `review.json` is reported and never overwritten.

## Code

| Target | Holds |
|---|---|
| `StoryboardCore` | The storyboard, the timeline and the review file |
| `StoryboardPresentation` | What the window shows and what each action does |
| `StoryboardPlayback` | Joins clips into one playable video, without rendering |
| `StoryboardViewer` | The SwiftUI app |

`just test` runs the tests, and `just lint` checks the style.
