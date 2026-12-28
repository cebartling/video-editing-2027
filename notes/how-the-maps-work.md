# How the animated maps work

How we made the maps in the [longer cut](longer-cut.md): the relief, the moving route, and the callouts that show photos and video where they were taken. The software is listed in [Tools used to make the videos](tools.md). [Later additions](#7-added-on-later-days) are near the end, and the 3D view from Day 5 has [its own note](how-the-3d-descent-works.md).

The main idea: **every photo, clip and ride record gets a time, and every time gets a distance along one route.** Once everything is measured in kilometers from the start, the map only needs to know where the dot is.

```mermaid
flowchart LR
    GPX[Planned route<br/>GPX] --> J[Joined route]
    FIT[Karoo recording<br/>FIT files] --> J
    FIT --> T[Time to distance]
    GP[GoPro<br/>GPS time] --> T
    DR[Drone<br/>file time] --> T
    PH[iPhone photos<br/>GPS position] --> S[Nearest point<br/>on the route]
    J --> T
    J --> S
    T --> K[Every item has a<br/>distance along the route]
    S --> K
    DEM[USGS elevation] --> R[Shaded relief]
    NAMES[USGS place names] --> L[Labels]
    K --> M[Map frames]
    R --> M
    L --> M
    B[Song beats] --> SL[Shot list]
    M --> V[Video]
    SL --> V
```

## 1. Tying everything together

### What each source knows

| Source | Time | Position | Role |
|---|---|---|---|
| Karoo FIT files | UTC, about one record a second | Yes, plus height and speed | The master record. It connects time to place. |
| Planned route GPX | None | Yes | Fills the places the Karoo missed |
| GoPro video | UTC from its GPS; the camera clock was 32 seconds fast | Yes, but often without a good fix | Uses time only |
| iPhone photos and Live Photos | Local time | Yes, with an accuracy estimate | Uses position |
| Drone video | UTC `creation_time` in the file | Not used | Uses time only |

No single source covers the day. The FIT files know when and where, but have gaps. The GPX knows the whole road, but not when we were on it. The photos know where they were taken, even while the Karoo was paused.

### Joining the FIT files and the GPX

The day had two FIT files, and the Karoo was paused for over three hours of the main climb. The route joiner, now part of [tools/ride-survey](../tools/ride-survey/README.md), makes one unbroken line:

1. Read both FIT files, merge the records and **sort them by time**.
2. Convert the FIT and GPX points to meters from a shared starting point.
3. Check that the ride followed the plan. The recording was a median of 2.4 m from the planned route.
4. Find real gaps: more than 60 seconds between records **and** more than 50 m between positions. A long time gap with no movement is just a stop.
5. In each gap, find the nearest point on the GPX to both ends, and insert the GPX points between them.
6. Mark the points that came from the plan, so we always know which parts were recorded and which were planned.
7. **Check the filled part with the photos.** Those taken during the pause fell along the planned route in the right order, all but one of the stops within 25 m.

The result is a list of points with a running distance: the ruler that everything else is measured against.

### Giving each item a distance

- **GoPro:** `clip start in GPS time + seconds into the clip`, then the FIT record at that time, then the nearest point on the joined route. The clips we checked landed within 7 m of it.
- **Photos:** nearest point on the joined route to the photo's own GPS position. This works even when the Karoo was paused.
- **Live Photos:** the short clip uses the position of its photo.
- **Drone:** `file start time + seconds into the clip`, matched to the FIT record like the GoPro.

**Always check the time difference to the matched record.** During a pause, the nearest record can be minutes or hours away, and the answer looks normal but is wrong. One GoPro clip matched a record three hours later. The Karoo was also paused when the drone took off, so we estimated those positions between the take-off point, known from photos, and the place where recording resumed.

### Two timelines

- **The ride's timeline** is real: UTC times and kilometers. It decides *where* a callout points.
- **The video's timeline** is made of song beats. Shots are a number of bars long, and cuts are rounded to whole frames at 23.976 fps. It decides *when* a map or clip appears.

The map joins the two with a short list of pairs: at this second of the map, the dot is at this kilometer. Hours of climbing can take 20 seconds, and the dot can slow down for a callout without being in the wrong place.

## 2. The relief, from USGS elevation data

These are not map tiles like those in a web map. USGS publishes elevation as GeoTIFF files, each covering one degree by one degree, with a height about every 10 m. We read the part we need and draw the map ourselves.

1. **Choose the frame.** Take the bounds of the route, add padding, round to 500 m and make it 16:9. The frame uses Web Mercator, the projection used by most web maps.
2. **Read only that window.** Rasterio opens the file over the web and fetches just the blocks it needs:

   ```python
   url = ("https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/"
          f"current/{tile}/USGS_13_{tile}.tif")   # tile is like n40w106
   with rasterio.open(url) as d:
       window = from_bounds(west, south, east, north, d.transform)
       heights = d.read(1, window=window)
   ```

   If the frame crosses into another file, read both and combine them.
3. **Resample** to a 3840×2160 grid, one height per pixel, and save it. Every widescreen map uses this one file.
4. **Shade it.** Smooth slightly, measure the slope, exaggerate it 1.5 times and light it from three directions. Color by height: greens low, tan higher, pale gray at the top.
5. **Check alignment** by comparing the heights with the Karoo's along the track, then shifting the map a few hundred meters. The match should get clearly worse.

The vertical video uses a second, taller read on the same grid, so the same coordinates work in both.

**Privacy:** the request shows the general area, so ask first. Pad and round the frame, and never send the track.

## 3. Place names

Download the USGS names file for the **whole state** and filter it on the computer. Each name's latitude and longitude goes through the same conversion as the route, which puts it on the right pixel. Names missing from the file came from trail signs in the photos and a land agency page.

## 4. Animation

Every frame is drawn from scratch by a function that takes a time and returns a picture. Nothing depends on the previous frame, so frames can be drawn in any order, on several cores.

For each frame:

1. **Find the dot.** Look up the distance for this time, averaged over a one-second window so it eases between speeds.
2. **Place the camera.** Follow the dot's average position over about two seconds, offset to leave room for the callout. Zoom changes on a logarithmic scale, which looks steady.
3. **Crop and scale the relief** to the output size.
4. **Draw the route:** solid orange with a white edge up to the dot, thin and faint beyond it.
5. **Draw labels,** hiding or moving any that would run into a callout, a heading, the elevation strip or the edge.
6. **Draw the elevation strip,** filled up to the dot, with the mile and height.
7. **Draw the callouts.**

Lines and markers are drawn at twice the output size and reduced, so they stay smooth. Text is drawn at the output size. Only the relief is scaled, so it goes slightly soft in close-ups.

Fades and moves use one easing curve, `v * v * (3 - 2 * v)`, which starts and ends gently.

## 5. Callouts

Each callout is one line of data, like this example:

```python
# source, caption, km along the route, seconds in, seconds out
('creek_clip', 'The creek crossing', 16.4, 2.4, 4.9)
```

- **The distance** places the white marker and one end of the connecting line. Both stay fixed to the ground as the map moves.
- **The card** stays in one part of the screen, so the eye knows where to look. It has a white frame and a caption.
- **It fades in** over about a third of a second, growing from 92% to full size, and leaves the same way.
- **Photos** are turned the right way up and scaled to fit. Signs are cropped so they can be read.
- **Video** is extracted beforehand as numbered images at 23.976 fps. Each map frame shows the image for the time since the callout appeared. If the clip runs out, the last image holds.
- **Drone clips** play at 80% speed, so each 29.97 fps source frame becomes one output frame.
- **The dot arrives as the card appears.** On short maps it slows down there; on long stretches it keeps going and the marker stays behind.

## 6. Into the video

1. Map frames go straight to ffmpeg, which writes a ProRes file with an exact frame count.
2. Each segment has six extra frames at each cut, used by the dissolves.
3. ffmpeg joins the maps, clips and photos and adds the music.

Test stills come first: any map at any second, in a moment. Then a 1080p preview for approval, then 4K from the same data.

## 7. Added on later days

The method above stayed the same for all five days. These parts were added:

- **Earlier days on the same map.** The frame grew to hold the whole trip. The opening map draws the earlier days in orange, fades them to a faint white line, then moves in and draws the current day.
- **Sharper close-ups.** With a frame that large, the relief went soft when zoomed in. The whole frame is now 7680×4320, and the day's close-up area has its own relief at twice that detail. The map blends from one to the other as it zooms in.
- **The whole trip as one line.** The last map draws the days one after another, about three seconds each. A framed picture from each day appears beside its part of the line, and the title and total miles come last.
- **A 3D view of a steep descent.** See [How the 3D descent works](how-the-3d-descent-works.md).

## 8. The code

The maps are in [tools/maps](../tools/maps/README.md). Everything that belongs to one ride is in a settings file kept with it: routes, place names, views, timing and callouts. The style is in the code, so it stays the same from day to day.

| File | Job |
|---|---|
| `route.py` | Reads GPX and FIT files, with the miles along them |
| `ground.py` | Reads USGS heights, for these maps and the 3D descent |
| `relief.py` | Downloads and shades the ground, and crops it to a view |
| `wide_maps.py` | The first three types of map, and the callouts |
| `day_map.py` | The short map of one day, for a trip video |
| `tall_maps.py` | What differs in the upright versions |
| `flat_map.py` | The settings and the commands |
| `drawing.py`, `output.py` | Lines, dots, words and saving video |

The widescreen maps were checked by rebuilding those of Days 4 and 5 from settings alone and comparing 32 frames with the original scripts. About half are identical, and no frame differs in more than 0.3% of its pixels. The differences are lines and labels a fraction of a pixel away, and labels that fade in slightly sooner.

**The short day maps** of the complete trip video were checked against ten frames of each of its five. At most about 0.6% of pixels differ visibly. One thing was changed on purpose: the name of the finish used to jump to the other side of its dot while the map moved in, and now it stays on one side.

**The upright maps** use the first three types, with their own views, timing and callouts. Larger words go below their places, callouts sit in the middle, and the strip becomes a rounded panel below them. They were checked the same way, against the Day 4 and Day 5 scripts for Instagram. The maps match just as closely, apart from the small credit line, which is now the same on every map.

## What is still manual

- **The distances** in the callout list, and the dot's pairs of seconds and miles. A tool should suggest them.
- **Laying out the upright maps.** Each needs its own settings, chosen by looking at stills.
- **Slowed drone clips.** Callouts play video at normal speed, so slow a clip down first.
- Choosing the photos, clips and captions, and approving the result.

## If you build this again

1. Pick one master clock. Here it was UTC from the FIT files.
2. Measure the offset of every camera against it, for every ride.
3. Build one route with a running distance, and record where each part came from.
4. Give every photo and clip a distance, along with how far away in time and space the match was.
5. Only then start on the map.
