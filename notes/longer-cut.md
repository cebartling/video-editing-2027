# Notes from the longer cut

What we learned turning the 2:23 video from the [second ride](second-highlight-video.md) into a 3:00 version with labeled maps and more callouts, plus a new vertical version. The software is listed in [Tools used to make the videos](tools.md).

The viewer asked for place names on the map, more photo and drone callouts, and a three-minute length. They approved the preview without changes ("Absolutely love it! The music sounds great"). It is still one viewer, and the individual choices were not tested separately.

## Maps can carry the story

The first version had two maps. This one has four, about 67 of 180 seconds, and one line continues through all of them:

1. **Opening:** title and a small state locator, then the route draws itself as the labels appear.
2. **First half:** the dot follows the road, with four callouts.
3. **The climb:** seven callouts and a summary at the end.
4. **The last stretch:** four drone clips, shortly before the arrival.

What made that work:

- **Each map picks up around where the last one stopped,** with footage in between. A mile and height readout keeps the viewer placed.
- **Callouts can play video.** Nine of the 15 did, from the GoPro, the drone and Live Photos. Every callout has a short caption.
- **Maps also work where the camera covered the ride.** The earlier notes asked about this. The second map covers a section with plenty of GoPro footage.
- **Callouts use moments that are not shown full screen.** The same place can appear twice, but not the same shot.

## Placing clips on the route

- **GoPro:** start time from its GPS, plus the offset into the clip, matched to the ride record.
- **Photos:** their own location, snapped to the nearest point on the route.
- **Drone:** start time from the file. The bike computer was paused for the first 100 seconds of the flight, so positions there were estimated between two known points.
- **Check the time gap to the nearest ride record.** A clip filmed during a pause otherwise snaps to the wrong place, with nothing to show it is wrong.

## Place names

- **Download names for the whole state,** then filter locally. One request, and it does not reveal the ride.
- **Official names are not always local ones,** and small lakes may be missing. Trail signs in the ride photos filled some gaps, and a land agency page confirmed another.
- **Leave out heights unless they are checked.** Peak heights read from the terrain data differed a little from the published ones as we remember them, so the labels show names only.
- **Do not label everything.** Six peaks and passes and one range were enough on the opening map.

## Label collisions

Nearly every fix was text running into something. Rules that came out of it:

- Hide labels under a callout, a heading or the elevation strip.
- Put the readout inside the strip, not above it, so the route cannot cross it.
- Near the frame edge, nudge a label inward instead of dropping it. Two peaks went missing because of an edge rule.
- Remove title shading along with the title. It was baked into the terrain image at first, where it would have darkened labels.
- Crop photos of signs, or they cannot be read at callout size.

Test stills at chosen times took about a second for a whole batch, and caught all of these before a full render.

## Changing the length

- **Start from the original song, not the shortened one.** The full song was 3:10, so three minutes needed only a 9.5-second cut instead of 48 seconds.
- The same search for matching beats found the join. It removed exactly three bars, so the bar count stayed intact.
- Shots stay in bars. Only the beat list and shot list changed, and every cut landed on a beat again.
- **Keep each version in its own folder.** The approved version stayed untouched, and both can be rebuilt.

## Vertical version

- 81 seconds, up from 68. The maps were laid out again for the tall frame, not cropped.
- The callout sits above the dot instead of beside it, and the elevation strip moves up, clear of the app's buttons.
- Fewer peaks and callouts fit: 11 callouts instead of 15, and only the peaks nearest the route.
- Start the music on a downbeat after the join, so the join is not in the short version at all.

## Render times

On an M3 Max, for the 3:00 version:

| Step | 1080p | 4K |
|---|---|---|
| Maps and photos | | 18 min |
| GoPro and drone clips | | 2 min, at the same time |
| Joining and encoding | | 4.5 min |
| Total | 2.5 min | 23 min |

Map frames are the slow part. Lines and markers are drawn at twice the output size and then reduced, which is a lot of pixels in 4K. Drawing only the area that changes, or using the GPU, is the first thing to try.

The 4K matched the approved preview on all 4,331 frames (median SSIM 0.986, lowest 0.931). The five lowest frames were all in dissolves. The audio was identical.

## When a video changes, so does everything around it

The description, captions and posts all mentioned the old version in some way: its length, its maps or its credits. The new data source also needed a credit. A tool should keep these with the shot list and flag them when the video changes.

## What this adds to the tool

- Callouts as a type of item on a map: source, caption, place on the route, time in and out
- A label list with rules for when to hide or move each label
- Quick stills at chosen times, before any render
- Versions of a video that share sources but keep their own shot list and beats
- Text for each place the video is posted, tied to a version

## Still open

- How much map is too much? This was over a third of the video.
- Should captions be written by the user? The agent wrote these, and they were approved as part of the whole.
- Does the same map style hold up across a multi-day trip?
