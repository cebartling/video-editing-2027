# maps

Draws the maps in the ride videos. There are two programs, which share the USGS ground, the colors and the fonts:

- [`flat_map.py`](#flat-maps): animated maps from above, with a moving dot, place names, photos and videos, widescreen or [upright](#upright-maps)
- [`descent.py`](#the-3d-descent): a 3D view of a steep descent

[How the animated maps work](../../notes/how-the-maps-work.md) and [how the 3D descent works](../../notes/how-the-3d-descent-works.md) explain the methods.

Needs [uv](https://docs.astral.sh/uv/) and ffmpeg on a Mac. The United States only, because the ground comes from the USGS.

**Keep the settings and tracks with the ride, not in this repository.** They show where and when you rode.

**`fetch` shows the USGS the general area,** so decide first whether that is fine. The track itself is never sent.

## Flat maps

```sh
uv run flat_map.py fetch maps.json                  # download the ground, once: a few minutes
uv run flat_map.py names maps.json names.txt        # list the places near the route
uv run flat_map.py still maps.json rim 1,5,9        # look at a few seconds of the map called rim
uv run flat_map.py video maps.json rim rim.mp4      # silent
```

- Add `--width 3840` to `still` or `video` for 4K. Run nothing else beside it.
- `video` replaces a file that is already there.
- Beside the settings, `fetch` makes `terrain/`, `still` makes `stills/`, and callout videos leave their frames in `callouts/`. All can be deleted and made again.

### Settings

One file holds every map of a ride. Paths are relative to it.

```json
{
  "days": ["day1.gpx", "day2.fit"],
  "closeup": [820, 280, 1580, 980],
  "start": { "text": "FIRST HUT" },
  "finish": { "text": "SECOND HUT" },
  "names": {
    "bald-hill": { "text": "BALD HILL", "at": [38.01, -108.02], "kind": "peak", "side": "right" }
  },
  "maps": { "rim": { "type": "follow" } }
}
```

- `days` is every day so far, in order. **The last one is today's route.** The others are drawn faded. A FIT file gives the bike computer's own miles. A GPX file is measured, so its miles can differ a little.
- `names` are the places to label. `kind` is `peak` or `place`. `side` is `right`, `left` or `below`. The `names` command finds them in the [USGS names file](https://www.usgs.gov/us-board-on-geographic-names/download-gnis-data) for the state, which you download yourself. Add `--near 2` to change how many miles from the route it looks.
- `start` and `finish` label the ends of today's route on `follow` maps. Both are optional, and can have an `offset`, `anchor` and `size`.

Optional:

- `miles`: the length of today's route, such as the one the bike computer gave. A GPX file is then stretched to match it.
- `closeup`: an area with sharper ground, used when a map zooms in. Run `fetch` again after changing it.
- `tall`: the ground for [upright maps](#upright-maps).
- `heights`: the lowest and highest meters on the elevation strip. Otherwise it fits the day.
- `frame`: the area to download, as west, south, east and north in Web Mercator meters. Otherwise it fits around `days`.
- `colors`: the ground's color at each height in meters, lowest first, such as `[[0, [74, 92, 72]], [900, [146, 138, 116]]]`. The default suits land above 1,750 m.

**Map units:** views and areas are measured on the downloaded frame, which is 3840 across and 2160 down. A view is the middle of the picture and how much of the frame it shows across: `[x, y, width]`. `[1920, 1080, 3840]` is everything.

**Seconds** are counted from the start of each map.

### The grade and heights of a ride

```sh
uv run flat_map.py profile maps.json profile.json
```

This writes the heights and grades along today's route, for the [grade and elevation chart](../ride-video/README.md#the-grade-and-the-elevation-chart) in a video. Run `fetch` first.

- Heights come from the USGS, as on the maps.
- Grades come from the air pressure in a FIT file, over a tenth of a mile. The USGS measures the ground, so its grades are wrong on bridges and in tunnels. Changes while stopped are left out, because they are only the weather.
- A GPX file has no air pressure here. Its grades come from the USGS, over 0.4 miles.

### Following the route

```json
{
  "type": "follow", "seconds": 14, "heading": "ALONG THE RIM",
  "start": [700, 500, 1180], "width": 190,
  "dot": [[0.8, 0], [2.4, 3.8], [4.5, 3.8], [12.9, 11]],
  "names": ["bald-hill"],
  "callouts": [
    { "title": "Across the canyon", "source": "photo.jpg", "mile": 3.8, "from": 2, "to": 4.3 },
    { "title": "Up ahead", "source": "clip.MP4", "start": 325.5, "mile": 4.6, "from": 4.8, "to": 7 }
  ]
}
```

- It starts at the view in `start`, then moves in until `width` map units fit across.
- `dot` and `callouts` work as they do in a [rough map](../storyboard-prep/README.md#rough-maps), so they can be copied from the storyboard. Here a callout needs a `source`, and a video plays at its normal speed.
- `names` picks from the ride's names. Leave it out for all of them.

Optional:

- `headings`, instead of `heading`: several that take turns, such as `[{ "text": "A HERD!", "from": 2.4, "to": 7.4 }]`.
- `shift`: how far the middle of the picture is from the dot, right and down, as parts of the picture's width. `[0.2, 0.05]` puts the dot left of the middle and a little above it.
- `names_from`: when the place names appear. Otherwise they are there from the start.
- `strip`: `false` leaves out the elevation strip, with its mile and height.

### The tour so far

```json
{
  "type": "overview", "seconds": 22.8,
  "title": "THE TOUR: DAY 2", "subtitle": "First Hut to Second Hut", "date": "June 2", "facts": "33 miles",
  "view": { "from": [1920, 1080, 3840], "to": [1360, 750, 2340], "start": 7, "length": 12 },
  "title_out": 7.4,
  "earlier": { "start": 2.6, "length": 4.6, "fade": 7.8 },
  "today": { "start": 9, "length": 10.4 },
  "names": { "bald-hill": 3 },
  "places": [
    { "text": "FIRST HUT", "day": 1, "part": 1, "in": 4.2, "offset": [34, -10], "anchor": "lm", "size": 24, "strength": 0.8 }
  ]
}
```

- `earlier` draws the earlier days, then fades them. It is ignored on the first day.
- `names` says when each name appears.
- `places` ties words to a route: `part` is how far through that day, from 0 to 1. `anchor` is a [Pillow text anchor](https://pillow.readthedocs.io/en/stable/handbook/text-anchors.html).
- `from_black` is optional, and fades the map in.
- `dots` is optional: when the dots for the first start, today's start and today's finish appear.

### The whole trip

```json
{
  "type": "trip", "seconds": 30,
  "title": "START TO FINISH", "facts": "2 days   |   60 miles", "date": "June 1 and 2",
  "view": { "from": [1900, 1080, 3680], "to": [1920, 1080, 3840], "start": 0, "length": 28 },
  "pictures": [
    { "source": "one.jpg", "at": [1500, 812], "caption": "Day 1   |   27 miles" },
    { "source": "two.jpg", "at": [110, 150], "center": [0.6, 0.32], "caption": "Day 2   |   33 miles" }
  ]
}
```

- Each day takes 3.1 seconds. The title follows the last, about 1 + 3.1 × days seconds in.
- There is one picture for each day. `at` is its top left corner in a 1920×1080 picture, and `center` is the part of the photo to keep.
- `places` works as in the overview.

### One day of a trip

A short map for each day of a longer video. It starts on the whole frame, moves in to today's route in about three seconds, and shows callouts on the right.

```json
{
  "type": "day", "seconds": 14, "title": "DAY 2", "subtitle": "First Hut to Second Hut   |   33 miles",
  "stops": ["TRAILHEAD", "FIRST HUT", "SECOND HUT"],
  "dot": [[1, 0], [3, 8], [5.7, 8], [13.4, 33]],
  "callouts": [{ "title": "The valley below", "source": "photo.jpg", "mile": 8, "from": 3, "to": 6 }]
}
```

- The camera needs no settings. It fits today's route into the space below the title and left of the callouts.
- `stops` names the start of every day so far, then today's finish.
- `dot`, `callouts` and `names` work as they do when [following the route](#following-the-route).
- `finish_side` is optional: `left`, `above` or `below`. It is normally `left`. Use another if the finish ends up near the left edge.
- `late_names` is optional: names that wait until the map has moved in, because they are crowded before that.

Make a settings file for each day, in its own folder, because the last of the `days` is today. Set `frame` to choose how much of the tour shows at the start.

### Upright maps

For phones, 1080×1920. Add `"shape": "tall"` to any map except a `day`, which has no upright version. It has its own entry beside the widescreen one, since its timing, views and callouts differ. A `follow` map otherwise has the same settings.

They need their own ground, because an upright picture reaches above and below the widescreen frame. Set the area at the top of the file, in map units, then run `fetch` again:

```json
"tall": { "area": [480, -1250, 3300, 3750], "closeup": [400, -400, 1900, 1500] }
```

- `area` can go past the edges of the frame, so numbers can be negative or above 2160. A view needs a height of 16/9 of its width.
- `closeup` is optional, as for widescreen.

**The tour so far** has a shorter title and no `subtitle`, `date` or `title_out`:

```json
{
  "type": "overview", "shape": "tall", "seconds": 9,
  "title": "33 MILES", "facts": "All of them uphill",
  "view": { "from": [1930, 1290, 2820], "to": [1930, 1290, 2735], "start": 0, "length": 9 },
  "earlier": { "start": 0.3, "length": 2.4, "fade": 2.9 },
  "today": { "start": 3.6, "length": 5 },
  "locator": {
    "title": "THE MOUNTAINS", "subtitle": "Western Colorado",
    "outline": [[41, -109.05], [41, -102.05], [37, -102.05], [37, -109.05]]
  }
}
```

- `locator` is optional: a small outline of the state, with a dot in the middle of the ride. Add `at` to put the dot elsewhere.
- `title_top` is optional, and moves the title up or down. It is normally 280.

**The whole trip** takes 1.55 seconds a day and has no `date`. Picture corners in `at` are for a 1080×1920 picture.

## The 3D descent

```sh
uv run descent.py fetch descent.json                 # download the ground, once
uv run descent.py still descent.json 1,8,15          # look at a few seconds
uv run descent.py check descent.json                 # measure how smoothly it moves
uv run descent.py video descent.json descent.mp4     # 24 seconds, silent
```

- Add `--tall` to `still`, `check` or `video` for the 13-second upright version.
- Add `--width 3840` to `still` or `video` for 4K. Run nothing else beside it.
- `video` replaces a file that is already there.

`fetch` puts `ground.npz` beside the settings, and `still` puts pictures in `stills/` there.

`fetch` asks for a much smaller area than the flat maps do, about 3 km across, plus the country around it.

### Descent settings

```json
{
  "title": "THE HILL",
  "track": "ride.gpx",
  "start": "2026-01-02T12:05:00-07:00",
  "end": "2026-01-02T13:05:00-07:00",
  "lidar": { "project": "XX_Example_2020_D20", "zone": 12, "size": [3200, 2600] }
}
```

- `track` is a GPX file with times, relative to the settings file.
- `start` and `end` are when the riders left the top and reached the bottom. The time zone is required, and is the one shown on screen.
- `lidar` names a USGS 1 m project, its UTM zone, and the area to download in meters, east-west then north-south. The area is centered on the track that is shown. Find the project and zone in the file names on the [USGS download page](https://apps.nationalmap.gov/downloader/): `USGS_1M_<zone>_x…y…_<project>.tif`.

Optional:

- `show`: two times, for how much of the track to draw. Otherwise it is five minutes either side of the descent.
- `colors`: low ground, then high ground, such as `[[168, 142, 108], [158, 96, 66]]`. The default suits red rock.
- `camera`: changes to the `wide` or `tall` layout, such as `{ "wide": { "close": 500, "turn": [-10, 30] } }`. The names and default values are in `LAYOUTS` in `descent.py`.

### In another script

```python
from descent import Descent

picture = Descent("descent.json", "wide", 3840).frame(12.5)  # a Pillow image
```

Times before the start or after the end work too, which gives the extra frames a dissolve needs.

The flat maps work the same way: `Ride("maps.json", 3840).map("rim").frame(4)`, from `flat_map`.
