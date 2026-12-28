# ride-survey

Puts a day's clips, photos and ride files on one timeline, and shows what each of them covers. Use it first, before choosing a story or clips.

Needs [uv](https://docs.astral.sh/uv/) and ffmpeg on a Mac.

```sh
uv run survey.py measure survey/survey.json    # about 10 seconds: report.md, measurements.json and route.gpx
uv run survey.py sheets survey/survey.json     # about a minute for an hour of clips: contact sheets, with the time and mile of each picture
```

**Keep the settings and the results with the ride, not in this repository.** `route.gpx` and the photos show where you were. The report has no coordinates, but it has times, and place names if you ask for them.

Everything goes beside the settings file, so give it a folder of its own. Sources are only read, and nothing is sent anywhere.

## Settings

Paths are relative to the settings file.

```json
{
  "time_zone": "America/Denver",
  "media": ["../..", "../../drone-footage", "../../stills"],
  "rides": ["../../fit/morning.fit", "../../fit/afternoon.fit"],
  "planned": ["../../fit/planned-route.gpx"],
  "places": ["../map/DomesticNames_CO.txt"]
}
```

- `media` lists folders. Folders inside them are not searched. The kind of each file comes from its name: `GX…` and `GH…` are GoPro clips, `dji…` are drone clips, and other videos are phone clips. A video with the same name as a photo is its Live Photo clip, and is left out.
- `rides` are FIT files, straight from the bike computer. Do not use exports from Strava, because its rules do not allow AI to read them. Several files are joined into one ride. Without any, there are no miles, stops or speeds.
- `planned` routes are optional GPX files. The report says how much of the ride followed each one.
- `places` are optional [USGS lists of place names](https://www.usgs.gov/us-board-on-geographic-names/download-gnis-data), for one state each.
- `camera_fast` corrects the GoPro's clock, in seconds. Use a minus sign if it is slow.

## What the report shows

- **Sources:** how many of each, and the files it could not use or that have no time
- **Clocks:** how far off the GoPro is, and how that was found
- **The ride:** miles, time, heights and a profile
- **Stops and missing stretches.** A pause in the ride file is a stop only if the place and height stayed about the same. Otherwise the ride went on without being recorded.
- **Planned routes** and **places passed**
- **Hardest hits,** to find crashes
- **What was recorded when,** hour by hour, and where nothing was
- **The day:** every clip and photo in order, with its time and mile

`measurements.json` has the same for other tools, with the motion in every second of each GoPro clip.

## How the clocks are matched

The ride file's clock is the reference.

1. A GoPro clip with a good GPS fix is placed by its GPS time.
2. The other clips use the camera's clock, corrected by the usual difference in the clips that have GPS.
3. If no clip has GPS, the shaking of the camera is matched to the speed of the bike. On three rides with GPS, this was within about a second of the right answer.
4. If the match is not clear, the report says so. Compare a clip with a photo of the same moment, and set `camera_fast`.

Drone and phone files hold their own time, which is used as it is. The local time in a drone's filename can be an hour off, so it is ignored.

## Contact sheets

- GoPro clips get a frame every 10 seconds. Change it with `--every 20`. Drone and phone clips get one every 3 seconds.
- Frames are kept in `frames/`, and only missing ones are made again.
- `frames/`, `photos/`, `telemetry/` and `sheets/` can be deleted and made again.

## Code

| File | Holds |
|---|---|
| `survey.py` | The settings, the report and the commands |
| `ride.py` | The ride file: miles, pauses, stops and planned routes |
| `camera.py` | Clip times, the clock and hits |
| `gpmf.py` | Reads the GoPro's telemetry |
| `sheets.py` | Contact sheets |

`just test` runs the tests.
