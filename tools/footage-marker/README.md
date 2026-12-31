# footage-marker

A Mac app for marking recordings: which parts are good, which are the highlights, and which to leave out. It plays forward and backward, and steps one frame at a time.

![The Footage Marker window: recordings on the left, the video, and a timeline with one good part and three highlights](documentation/images/footage-marker-001.jpg)

Needs ffmpeg and Swift. Give full paths, from the top of the repository:

```sh
just marker::prepare /ride/work/footage /ride/GX010001.MP4 /ride/GX010002.MP4
just marker::open /ride/work/footage
```

`prepare` makes 1080p copies that are quick to step through, about 2 GB for 16 minutes. The recordings themselves are only read. Run it again to add recordings, naming all of them: copies already made are kept, and so are your marks.

**Keep the folder with the ride, not in this repository.** To give the footage a title, run `prepare.py` directly with `--title "Mount Nebo"`.

## Marking

1. Press `I` where a part starts and `O` on its last frame.
2. Press `G` for good, `H` for highlight or `B` for bad. Without an `O`, the part ends at the frame on screen.
3. To change a part, click it. Drag its white ends, nudge them, rate it again, or type a note.

| Key | Does |
|---|---|
| Space | Play or stop |
| L, J | Play forward or backward. Press again for 2× and 4× |
| Shift+L, Shift+J | Play forward or backward at half speed |
| K | Stop |
| Left, Right | One frame. Hold to keep going |
| Shift+Left, Shift+Right | One second |
| Up, Down | Previous or next recording |
| I, O | Start and end of a part |
| G, H, B | Good, highlight, bad |
| Shift+G, Shift+H, Shift+B | Rate the whole recording |
| C, N | Crash or near miss on the frame on screen |
| [ and ] | Previous or next mark |
| P | Play the selected part. For a crash, 3 seconds either side |
| Option+Left, Option+Right | Move the start of the selected part by a frame |
| Option+Shift+Left, Option+Shift+Right | Move its end |
| Delete | Delete the selected mark. Click a mark first, including the small dot of a crash or near miss |
| Escape | Forget the selection or an unfinished part |
| Command+Z, Shift+Command+Z | Undo, redo |

A highlight can sit inside a good part. Good and bad never overlap: the newer one replaces what it covers. Footage without a mark means nobody has said, which is not the same as bad.

## What it writes

Only `marks.json`, in the footage folder, after every change. Times are seconds into the original recording, and `end` is just after the last frame:

```json
{
  "recordings": {
    "GX010001": [
      { "rating": "good", "start": 1.126, "end": 3.128, "note": "Rock garden" },
      { "rating": "near miss", "start": 2.044, "end": 2.085, "note": "" }
    ]
  }
}
```

A damaged `marks.json` is reported and never overwritten. Do not edit the file while the app is open, because the app does not read it again.

## Not yet

It does not show the clips suggested by the [ride survey](../ride-survey/README.md#suggesting-moments), and the survey does not read `marks.json`. It has only been tried with GoPro recordings.

## Code

| File or target | Holds |
|---|---|
| `prepare.py` | Makes the copies and `footage.json` |
| `MarkerCore` | Recordings, marks and the marks file |
| `MarkerPresentation` | What the window shows and what each command does |
| `FootageMarker` | The SwiftUI app and its player |

`just test` runs the tests, and `just lint` checks the style. `FootageMarkerTests` shows a window for a few seconds, because it sends real clicks and keys.
