# Notes from surveying a second ride

What changed when we looked at a second, very different day: a loaded bikepacking route on gravel roads, with two riders. This covers the survey only; see the [notes from making the video](second-highlight-video.md) for the rest.

| Source | Amount |
|---|---|
| GoPro HERO11 Black | 12 recordings (one split into two files), 57 minutes |
| DJI Neo 2 | 8 clips, about 7 minutes |
| iPhone | 72 photos, nearly all with a 1–3 second Live Photo clip |
| Hammerhead Karoo | 2 FIT files for one day |

## What did not carry over from the first ride

- **A gap in the FIT file is not always a stop.** One gap lasted 3 hours 11 minutes, but its two ends were 4.8 km and 538 m of climbing apart. Photos taken in between show the ride continuing. Compare position and height across each gap: if they changed, the data is missing.
- **Moving is not the same as riding.** The rider pushed the bike on the climbs. About 20 of the 57 minutes were at walking pace (1.5–6.5 km/h) and 32 were faster. Slow riding overlaps with pushing, so speed alone cannot separate them. Stills can: one arm reaching across to the bars, and the bike off to one side.
- **The camera covers only part of the day.** All the GoPro footage falls within about 2 hours 20 minutes of a 7½-hour day. The big climb exists only in photos, and the arrival only on the drone. Spreading clips evenly over riding time would miss both.
- **The clock offset changes.** The GoPro was 32 seconds fast, against 25 on the first ride. Measure it for every ride.
- **There may be no action peak.** The largest impact was 4.5 g, from handling the bike while stopped. The first ride's crash was 12.4 g. The video needs a story, not a crash, to build toward.

## New things to handle

- **More than one ride file for a day.** Merge them and sort by time. Our first script read them in filename order and reported "0% moving" for footage that was 90% moving.
- **Lens smudges.** One appeared partway through a recording and stayed for the rest of the day. The check on stills should look for marks that stay in the same place.
- **Live Photos.** Each is a photo plus a short 1920×1440 clip, often at a variable frame rate. Pair them by filename.
- **Files from the next day.** The evening and following morning may belong to this day's story. The user decides.
- **Small stills mislead.** Boulders looked like a flock of sheep in a 480-pixel frame. Look at a larger still before describing or relying on something.

## Reusable steps

These were the same for both rides, and are now a tool, [ride-survey](../tools/ride-survey/README.md):

1. List every file with its duration, format and UTC time.
2. Extract the GoPro telemetry track and read its motion and GPS data.
3. Read and merge the ride files, then measure the camera's clock offset.
4. Rank impacts, and flag gaps where the position changed.
5. Make contact sheets.
6. Put all sources on one timeline, and show what part of the day each one covers.

The last step was the most useful one here. It showed the shape of the story, and the holes in it, before any clips were chosen.
