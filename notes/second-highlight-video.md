# Notes from the second highlight video

What we learned making a 2:23 video from a loaded bikepacking day on gravel roads. It follows the [survey of the same ride](second-ride-survey.md) and builds on the [notes from the first video](first-highlight-video.md).

This is still one viewer. The preview was approved without changes, but individual choices were not tested separately.

## Story first

The first video spread clips across the ride and built toward a crash. This day had no crash, and the camera missed the biggest climb and the arrival. What worked:

1. **Put every source on one timeline** and see which part of the day each one covers.
2. **Find the ending first.** Here it was a drone shot arriving at the destination.
3. **Outline the day in a sentence or two,** then choose clips to fill the outline.
4. **Let each source do what it is good at:** GoPro for the descent, photos and a map for the climb, drone for the arrival, photos for the evening.
5. **Match the song's shape to the day's shape.** The loudest part landed on the climb and the overlook, and the quiet ending on the arrival.

A storyboard showing the start, middle and end of every shot, with times, was enough for the user to approve the edit before anything was rendered.

## Filling a gap in the ride recording

The bike computer was paused for 3 hours 11 minutes. The planned route file filled the gap:

- **Check that the plan was followed.** Where both existed, the recorded track was a median of 2.4 m from the planned route.
- **Check the gap itself with photo locations.** All but one of the stops were within 25 m of the route, in the right order. The other was about 40 m away.
- **Use the recording where it exists** and the planned route only in the gap. Keep track of which is which.
- **Label totals honestly.** Climbing across the gap is only the height difference between its ends, so it is a minimum: "3,400+ ft".
- Joining the photo points with straight lines gave 5.6 km. The road was really 7.5 km.

Strava exports are still off limits, as in #2.

## Animated maps

Two map sequences, 14 and 16 seconds:

- **Opening:** the title appears, then the whole route draws itself.
- **The climb:** the map zooms in and follows a dot. Photos appear at the places they were taken, above an elevation profile and a height counter. This covered the part of the day with no video.

Details worth keeping:

- **Terrain:** shaded relief from USGS 1/3 arc-second elevation data, which is public domain. The live export service kept timing out. Reading just the needed area from the published files was quick and reliable.
- **Privacy:** ask before downloading. The request shows the general area. Pad and round the area, and never send the track.
- **Check alignment:** compare terrain height with the bike computer's altitude along the track, then shift the map a few hundred meters each way. The match should get clearly worse.
- **Draw lines, dots and text at the output size** for every frame, over a scaled terrain image. They stay sharp at any zoom; the terrain softens slightly in 4K close-ups.
- **Switchbacks need a zoom.** At full-route scale they merge into a blob.
- **Do not repeat photos.** Use different shots of the same places on the map and full screen.
- Two sources can disagree on height. The terrain data and the bike computer differed by about 110 ft at the finish.

## Music that drifts in tempo

The first song had a fixed tempo. This one was played by hand and moved between about 73 and 78 BPM, so a fixed grid would slip off the beat.

- **Track every beat** and store the list of times. Cuts then refer to a beat number, not a calculated time. Two tracker settings agreed on every beat.
- **Finding the start of a bar:** chord changes were misleading, because they came half a beat early. Bass strength settled it.
- **Shortening a song:** compare the harmony around pairs of beats to find repeated sections, then jump between matching beats with a 50 ms crossfade just ahead of the beat. The song went from 3:10 to 2:23, and the user said the join sounded right.
- **Slower songs need fractions of a bar.** One bar was about 3.2 seconds, so riding clips were 1.5 bars and most photos one bar.

## Choosing music

- The agent cannot hear music. It can shortlist by tempo, loudness over time, brightness and license. The user picks by ear.
- **Ask about vocals first.** It would have saved a round of searching.
- When a song has vocals, a local transcript shows whether the lyrics suit the video.
- Look for artists who publish instrumental versions under the same license.
- The license can differ between two songs by the same artist, so check each one.
- Respect sites that block automated access or require an account. The user downloads the final file, and a checksum confirms it matches the one used for the preview.

## Checks that caught something

| Check | What it caught |
|---|---|
| Larger stills | Boulders mistaken for sheep; a parked car in a chosen clip |
| Stills from the start, middle and end of each clip | A rider barely in the frame |
| Looking at rendered text | A missing character drawn as an empty box |
| Sorting ride records by time | Wrong "not moving" results |
| Frame counts for every segment | Nothing this time, but it makes joining predictable |
| Comparing 4K with the approved preview | Nothing: every frame matched closely (SSIM 0.965 or higher), and the audio was identical |

## What this adds to the tool

- An outline step before clip selection
- A joined track that records where each part came from
- Map sequences as a type of shot, alongside video and photos
- A beat list instead of a tempo and start time
- A way to shorten a song at matching beats
- The same shot list rendered at preview and final sizes, so approval carries over

## Still open

- Would the map sequences work as well when the camera covered the whole ride?
- How should a multi-day trip share its style, and should each map continue from the last?
- Moment suggestions from #2 have still not been tested against footage the user marked in advance.
