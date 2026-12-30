# ride-survey

Puts a day's clips, photos and ride files on one timeline, and shows what each of them covers. Use it first, before choosing a story or clips.

Needs [uv](https://docs.astral.sh/uv/) and ffmpeg on a Mac.

```sh
uv run survey.py measure survey/survey.json    # about 10 seconds: report.md, measurements.json and route.gpx
uv run survey.py sheets survey/survey.json     # about a minute for an hour of clips: contact sheets, with the time and mile of each picture
uv run survey.py clips survey/survey.json 448:24 0019:1:30    # a closer look at the moments you might use
uv run survey.py moments survey/survey.json    # suggests clips for the video, and keeps a log of what was decided
uv run survey.py outline survey/survey.json    # checks the story against what was recorded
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
- `camera_fast`, `drone_fast` and `phone_fast` correct the clocks of the GoPro, the drone and the phone, in seconds. Use a minus sign for a slow one. `phone_fast` moves the photos too.
- `clip_starts` says when single clips started, such as `{"GX010001": "2024-05-01 09:05:00"}`, in the time zone of the ride. Use it when the camera lost its clock, so that no one correction fits. It wins over GPS and the settings above. If the bike computer is in the picture, its clock and distance tell you when a clip was made.

## What the report shows

- **Sources:** how many of each, and the files it could not use or that have no time
- **Clocks:** how far off the GoPro and the drone are, and how that was found
- **Drone clips:** size, quality and flight data of each one, and which may be compressed copies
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

The drone's clock is found in another way, from the flight data inside its clips:

1. For each clip, the report tries every clock error up to 5 minutes either way, and picks the one that puts the drone closest to the rider.
2. A clip counts only if that brings the drone within 30 m, and no very different error is nearly as good. So it takes a clip of the drone following a moving bike. Clips made at a stop say nothing about the clock.
3. If the clips that count differ by more than 10 seconds, or there are none, the report says the error is not known. Compare a clip with a photo, and set `drone_fast`.

**This is good to a few seconds, not better,** because the drone flies a little ahead of the rider or behind. On two rides, the drone's clock was about 3 seconds slow.

The time in a drone's file is used, not the local time in its filename, which can be an hour off. Phone times are used as they are, because phones set their own clocks.

## Checking drone clips

An app or a website can hand you a smaller copy of a clip. The report warns about a clip that is smaller than 4K, has less than 20 megabits a second, or has lost its flight data. Clips straight from a DJI Neo 2 had 25 to 65 megabits a second. If you see a warning, look for the original on the drone before you edit.

Flight data can be inside the clip, in an `.SRT` file beside it, or both. Only the data inside the clip is used for the clock. "Without places" means the drone did not know where it was.

## Contact sheets

- GoPro clips get a frame every 10 seconds. Change it with `--every 20`. Drone and phone clips get one every 3 seconds.
- Frames are kept in `frames/`, and only missing ones are made again.
- `frames/`, `photos/`, `telemetry/` and `sheets/` can be deleted and made again.

## Previews of moments

After the contact sheets, make a list of the moments that look good. `clips` shows three frames of each: the start, and 2.5 and 5 seconds later. That is enough to see whether something happens, and to compare many moments at once. Above them are the time, the mile, and the mean speed over the 5 seconds.

- A moment is a clip and where to start: `448:24` is 24 seconds into the clip whose name ends in 448, and `448:1:30` is a minute and a half in. For a drone clip, use its number, such as `0019`.
- They are shown in the order given, 30 to a sheet, in `sheets/clips-1.jpg` and so on. The next run replaces them. Forty moments take about 25 seconds.
- The speed comes from the bike computer, at the time the clip gives. It is 0 while the computer was paused, and can be wrong for a drone or phone whose clock is off by more than a few seconds.

## Suggesting moments

`moments` suggests about 60 five-second GoPro clips, and every suspected crash. It divides the time the bike was moving into equal parts, because on a good ride most of that is worth using, and takes the bumpiest five seconds from the middle half of each part. It needs a ride file.

**It has worked on two rides.** The goal was for the rider to keep 40 of the 60 clips:

| | Designed with this ride | Tested on another ride |
|---|---|---|
| Clips kept | 56 of 60 | 59 of 60 |
| Good footage that was riding time | | 95% (goal 90%) |
| Riding time that was good | | 88% (goal 80%) |
| Real crashes suggested | 1 of 1 | There were none |

For the second ride, the rider marked 16 minutes of footage before seeing any suggestions. They had already made a video from that ride, so they knew the footage.

Both tests took the middle of each part, not the bumpiest spot.

**It still misses many of the best parts.** On the second ride, 29% of the suggested footage was in the highlights the rider marked. Taking the bumpiest spots raises that to 51%, and random spots would average 37%. That came from the same marks that gave us the idea. On a third ride, a long and smooth gravel day, it did not help: 14% of the suggested footage was in the highlights, and random spots would average 16%. Smooth highlights, such as berms, are easy to miss. To choose highlights yourself, use the [footage marker](../footage-marker/README.md).

1. Run `moments`. It writes the log, `moments.json`, and stills of every clip nobody has checked, in `sheets/moments-1.jpg` and so on.
2. Look at the stills, or let the agent do it. In the log, set `checked` to true, and give the clip a `title` and a `type`: action, scenery, people or story. Reject a clip with a motor vehicle, a hidden trail, haze or a hose across the picture: set `status` to `rejected`, `decided_by` to `agent`, and say why in `note`.
3. Run `moments` again. Each rejected clip is replaced by another from the same part of the ride. Repeat until the stills look right. If a part has nothing better, keep the clip and say so in `note`.
4. Make the clips, and open them in the [storyboard viewer](../storyboard-viewer/README.md):

   ```sh
   uv run ../storyboard-prep/storyboard_prep.py survey/moments-plan.json survey/moments
   just viewer::open /full/path/to/survey/moments    # from the top of the repository
   ```

5. Like or don't like each clip, then run `moments` again to put the answers in the log. Repeat step 4 to see the replacements.

- A clip with a decision is never suggested again, changed or removed. Moments you add to the log yourself count too, with `source` set to `user`.
- A suspected crash is any hit of 4 g or more, with the 4 seconds before it and the 6 after. Most are false alarms, such as someone handling the bike, but only the user can reject one.
- Haze looks like a pale, milky patch, and is easy to miss in small stills. It can last for several recordings, so compare with a clear clip from earlier in the ride.
- Three stills can miss something that passes quickly, so watch each clip before using it.
- Look at **What was recorded when** in the report first. If the camera missed an important part of the day, start from an outline, because these clips cannot show it.
- Drone clips, phone clips and photos are not suggested yet.

## The outline

The outline is the story of the video in parts, agreed before any shots are chosen. The agent writes it and the rider approves it. The tool only checks it, because the parts come from the story: on two finished videos, long stops did not reliably show where the parts began.

1. Read the report and the contact sheets, and ask the rider about the day. What mattered often cannot be seen in the footage.
2. Write `outline.json`, beside the settings:

   ```json
   {
     "title": "The Ridge Loop",
     "idea": "A long climb into the clouds, and a race home ahead of the rain.",
     "parts": [
       { "name": "Early start", "seconds": 15, "when": "before", "see": "Bikes on the car" },
       { "name": "The route", "seconds": 25, "map": true, "see": "The map draws the whole ride" },
       { "name": "The climb", "seconds": 45, "miles": [0, 6.5], "see": "Rock steps, then the first views" }
     ],
     "said": ["I thought we would never get there."],
     "questions": ["Did it rain before or after the summit?"]
   }
   ```

3. Run `outline`. It writes `outline.md`: the parts, their lengths, and what there is to work with in each one. **To check** lists parts with too little footage, and video, liked clips and suspected crashes that no part covers.
4. Change `outline.json` until the rider is happy, then set `approved` to the date.

- The `idea` says what the day was about, in a sentence.
- A part has `miles`, or `when` for `before` or `after` the ride, or neither, for a title. Parts can overlap or be out of order, for an opening shot from later in the day.
- `map` says that a map tells the part, so it needs no footage.
- `said` holds the rider's exact words. Never change them.
- Run `moments` and review its clips first, and the outline also counts the ones that were liked.
- Something recorded where two parts meet counts in both.

## Code

| File | Holds |
|---|---|
| `survey.py` | The settings, the report and the commands |
| `ride.py` | The ride file: miles, pauses, stops and planned routes |
| `join.py` | Fills in missing stretches from the planned route |
| `camera.py` | Clip times, the clock and hits |
| `gpmf.py` | Reads the GoPro's telemetry |
| `dji.py` | Reads the drone's flight data |
| `moments.py` | The moment log: what to suggest, and what was decided |
| `outline.py` | The outline: what each part has to work with, and what is missing |
| `sheets.py` | Contact sheets and previews |

`just test` runs the tests.
