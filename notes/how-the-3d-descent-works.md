# How the 3D descent works

The Day 5 video has a 24-second view of a steep hillside, with the camera following the riders down it. This explains why we made it, how it is drawn, and what to change for another place. The flat maps are covered in [How the animated maps work](how-the-maps-work.md).

Trail names, times of day and coordinates are left out because this repository is public.

## Why it exists

The descent was the hardest part of the trip: about 1,000 feet down in under a mile, taking 85 minutes. There was no video of it, only a few photos. On a flat map it is a short squiggle, which shows neither the steepness nor the time.

So this shot shows three things a flat map cannot: the shape of the hillside, the height still to lose, and the clock.

We checked the idea cheaply first. One script drew a top-down view and a rough raised view as still images. The creator approved the raised view before the moving camera was written.

## What the viewer sees

| Seconds | Camera | Track |
|---|---|---|
| 0–5 | Starts wide on the whole hillside, then moves in | The full track is a thin, faint line. The dot leaves the top at 1.6 s. |
| 5–18.6 | Follows the dot, turning slowly around it | Orange with a white edge behind the dot |
| 18.6–24 | Pulls back to the whole hillside | The dot reaches the bottom at 21.6 s |

The height is at the bottom left and the time of day at the bottom right, both changing with the dot. The orange line and dot match the flat maps.

## The parts

```mermaid
flowchart LR
    L[USGS 1 m lidar<br/>the hillside] --> B[Heights and colors<br/>saved once]
    D[USGS 10 m heights<br/>the background] --> B
    F[Ride recording] --> T[Cleaned track<br/>and steady clock]
    B --> R[Draw the ground<br/>and sky]
    T --> C[Camera]
    C --> R
    R --> O[Track, dots,<br/>height and time]
    T --> O
    O --> V[Video frames]
```

It is written in Python using NumPy and Pillow, with Rasterio for the elevation files. There is no 3D engine, and it runs on the CPU.

The code is in [tools/maps](../tools/maps/README.md#the-3d-descent):

| File | Job |
|---|---|
| `ground.py` | Downloads the heights, joins the two sets, and colors them |
| `track.py` | Cleans the track and runs the clock |
| `descent.py` | The camera, the drawing, both layouts and the commands |
| `drawing.py`, `output.py` | Lines, dots, words and saving video, shared with the flat maps |

The place, times, title and colors are in a settings file kept with the ride, not in the repository.

The Day 5 video was made with earlier scripts, which had all of this written into them. The tool was checked against them: given the same ground, the widescreen frames match almost exactly. The upright ones differ only along the edges of a few lines and in the added credit. The background heights are now downloaded directly instead of taken from the flat map, so distant ground looks very slightly different.

## 1. The ground

**Two sets of heights are joined:**

- **Near:** USGS 1 m lidar, 3.2 × 2.6 km around the descent. Gullies and ledges show at this detail; the 10 m data used for the flat maps smooths them away.
- **Far:** USGS 10 m heights, the same source as the flat maps, sampled every 16 m over 32 × 32 km. It fills the view to the horizon.

The lidar fades into the far data over its outer 120 m, so there is no visible edge:

```python
edge   = np.minimum(np.minimum(x, width-1-x), np.minimum(y, height-1-y))
weight = np.clip(edge / 120, 0, 1)
ground = lidar * weight + far * (1 - weight)
```

**Color and shade** use the same three light directions as the flat maps, with sandy tan low down and red-brown at the top. Heights are **not exaggerated**. The flat maps exaggerate slope 1.5 times in their shading, but here the steepness is the point, so it has to be true.

The shaded colors are worked out once, at the start. Frames only look them up.

## 2. The track and the clock

**Standing still makes a scribble.** The riders stopped often, and the GPS wandered while they did. Keeping a point only when it is at least 6 m from the last one removes this. The points are then lightly smoothed, and the line is drawn 1.5 m above the ground.

**The clock runs evenly.** The 85 minutes play in 20 seconds, about 255 times faster than real life. The dot goes where the riders were at each moment, so it slows down where they did. This shows how hard the descent was without having to say so.

**The dot must not jump.** The GPS stalled and then leapt ahead, which looked like a jerk at this speed. The position is averaged over up to four minutes either side. The window shrinks to nothing at both ends, so the dot starts exactly at the top and stops exactly at the bottom.

**Heights come from the lidar,** not the bike computer, which had drifted ([decision 6](decisions/0006-usgs-heights.md)). They are rounded to 10 feet.

## 3. The camera

The camera is downhill of the dot, looking back up. That way the hillside fills the frame.

| Setting | Wide | Close |
|---|---|---|
| Distance from the target | 2,050 m | 720 m |
| Angle above the target | 16° | 24° |
| Looking at | Mostly the middle of the descent | The dot |

- **It turns 40° over the whole shot,** at a constant rate. The movement makes the hillside look solid.
- **It follows an average of the dot's position** over about seven seconds, weighted toward the present, so small turns in the track do not shake it.
- **Distance changes on a logarithmic scale,** as the flat maps do for zoom.
- **Moves in and out use the same easing curve** as everything else.

## 4. Drawing one frame

The method is an old one for drawing landscapes from a grid of heights. Each column of the picture is worked out separately:

1. From the camera, step outward over the ground in that column's direction, from close by to 19 km. Steps are small near the camera and grow with distance. There are 1,500 at 1080p and 2,400 in 4K.
2. At each step, look up the ground height and work out which row of the picture it lands on.
3. Keep the highest row reached so far. Ground that does not rise above it is hidden behind something nearer.
4. For each pixel, find the first step that reaches it, which gives its distance. Pixels that no step reaches are sky.

```python
row     = horizon + focal * (camera_height - ground) / distance   # rows count down from the top
highest = np.minimum.accumulate(row, axis=0)                       # nearer ground hides farther
```

With the distance known, each pixel looks up its color at the exact spot on the ground.

Three details matter:

- **The camera never tilts.** The horizon is moved up instead, like a shift lens on a real camera. Upright things stay upright, and each column can be drawn alone.
- **Distant ground uses a blurred copy of the colors.** Without it, fine detail shimmers as the camera moves. The two copies mix where one pixel covers 0.6 to 1.4 m of ground.
- **Haze starts at 1.5 km** and thickens with distance, which adds depth and softens the coarse background.

The track, dots and labels go through the same camera math, so they stay fixed to the ground. They are drawn at twice the size and reduced, as on the flat maps.

Each frame depends only on its time, so frames are drawn on several cores at once. The shot takes about a minute at 1080p.

## 5. The upright version

Both versions share the drawing code. Each has its own layout: frame size, timing, camera and text positions. The upright one runs 13 seconds instead of 24, stays a little farther back, and aims above the dot to place it well in a tall frame. It was drawn again for the tall frame, not cropped.

## 6. Checking it

- **Stills first.** Any second can be drawn on its own, to check labels and framing.
- **Movement by numbers.** An agent cannot watch a video, so the `check` command measures the change from frame to frame. In the Day 5 shot the dot moves 1.9 m in a typical frame while the clock runs, and 8.6 m at most, and never freezes while the clock runs.
- **Places against photos.** For Day 5 we compared the dot's place and height with the pictures taken at those times. The tool does not do this; a still shows the time and height to compare.
- **With the music.** The silent shot was joined to each candidate song before the creator chose one.

## Limits

- **The track always shows, even behind a ridge.** The drawing code knows each pixel's distance but does not use it to hide the line. That was fine for this open hillside. Another place may need it.
- **It is a bare hillside.** The lidar heights have trees and buildings removed, and the colors are chosen, not photographed.
- **Overhangs cannot be drawn.** Each spot on the ground has one height.

## Making one for another place

1. Check that the USGS has 1 m lidar there. Coverage is not complete.
2. **Ask before downloading.** The request shows the general area. This one is much tighter than the flat maps' frames. Never send the track.
3. Write the [settings file](../tools/maps/README.md#descent-settings): the track, the start and end times, and the lidar project.
4. Run `fetch`, then draw stills of the start, middle and end. Adjust the distance, angle and turn.
5. Choose colors that suit the ground.
6. Run `check`, then make a silent 1080p version for approval.

It has been used for one place so far. Expect the camera to need adjusting for a hillside of a different size.
