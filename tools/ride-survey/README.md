# ride-survey

Puts a day's clips, photos and ride files on one timeline, and shows what each of them covers. Use it first, before choosing a story or clips.

Needs [uv](https://docs.astral.sh/uv/) and ffmpeg on a Mac.

```sh
uv run survey.py measure survey/survey.json    # about 10 seconds: report.md, measurements.json and route.gpx
uv run survey.py sheets survey/survey.json     # about a minute for an hour of clips: contact sheets, with the time and mile of each picture
uv run survey.py clips survey/survey.json 448:24 0019:1:30    # a closer look at the moments you might use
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
  "fill_from": "../../fit/planned-route.gpx",
  "places": ["../map/DomesticNames_CO.txt"]
}
```

- `media` lists folders. Folders inside them are not searched. The kind of each file comes from its name: `GX…` and `GH…` are GoPro clips, `dji…` are drone clips, and other videos are phone clips. A video with the same name as a photo is its Live Photo clip, and is left out.
- `rides` are FIT files, straight from the bike computer. Do not use exports from Strava, because its rules do not allow AI to read them. Several files are joined into one ride. Without any, there are no miles, stops or speeds.
- `planned` routes are optional GPX files. The report says how much of the ride followed each one.
- `fill_from` is the planned route that fills in missing stretches. Leave it out unless the report says something is missing and you rode that route.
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

A `~` before a mile means it is an estimate, inside a stretch that was filled in.

`measurements.json` has the same for other tools, with the motion in every second of each GoPro clip.

## Filling in a missing stretch

If the bike computer was paused while you rode on, the ride has a straight line where the trail should be. With `fill_from`, the planned route's points go there instead, and `route.gpx` is one unbroken line for the maps.

1. Both ends of the stretch are matched to the nearest place on the planned route, and the points between them are added. The route can run either way.
2. If an end is more than 150 m from the route, nothing is added, and the report says so.
3. Photos with a place check the result. The report says how far they were from the filled line.
4. The same photos set the estimated miles. Between them, the pace is taken as even.

**Look at `joined.png` before using the line.** Orange was recorded, blue was filled in, gray is the rest of the planned route, and white dots are photos. Blue should pass through the dots.

In `route.gpx`, added points are marked `planned route` and have no time or height, because nobody measured them. The flat maps can use the file, but the 3D descent cannot, because it needs a time for every point. The top speed, stops and heights use only what was recorded.

On a ride with 5 miles missing, this added the same points as the script that made that day's video.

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

## Previews of moments

After the contact sheets, make a list of the moments that look good. `clips` shows three frames of each: the start, and 2.5 and 5 seconds later. That is enough to see whether something happens, and to compare many moments at once. Above them are the time, the mile, and the mean speed over the 5 seconds.

- A moment is a clip and where to start: `448:24` is 24 seconds into the clip whose name ends in 448, and `448:1:30` is a minute and a half in. For a drone clip, use its number, such as `0019`.
- They are shown in the order given, 30 to a sheet, in `sheets/clips-1.jpg` and so on. The next run replaces them. Forty moments take about 25 seconds.
- The speed comes from the bike computer, at the time the clip gives. It is 0 while the computer was paused, and can be wrong for a drone or phone whose clock is off.

## Code

| File | Holds |
|---|---|
| `survey.py` | The settings, the report and the commands |
| `ride.py` | The ride file: miles, pauses, stops and planned routes |
| `join.py` | Fills in missing stretches from the planned route |
| `camera.py` | Clip times, the clock and hits |
| `gpmf.py` | Reads the GoPro's telemetry |
| `sheets.py` | Contact sheets and previews |

`just test` runs the tests.
