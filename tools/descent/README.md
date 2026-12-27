# descent

Draws a 3D view of a steep descent, with the camera following the riders down. [How the 3D descent works](../../notes/how-the-3d-descent-works.md) explains the method.

Needs [uv](https://docs.astral.sh/uv/) and ffmpeg on a Mac. The United States only, because the ground comes from the USGS.

```sh
uv run descent.py fetch descent.json                 # download the ground, once
uv run descent.py still descent.json 1,8,15          # look at a few seconds
uv run descent.py check descent.json                 # measure how smoothly it moves
uv run descent.py video descent.json descent.mp4     # 24 seconds, silent
```

- Add `--tall` to `still`, `check` or `video` for the 13-second upright version.
- Add `--width 3840` to `still` or `video` for 4K. Run nothing else beside it.
- `video` replaces a file that is already there.

**Keep the settings and the track with the ride, not in this repository.** They show where and when you rode. `fetch` puts `ground.npz` beside the settings, and `still` puts pictures in `stills/` there.

**`fetch` shows the USGS the general area,** 3 km or so across, so decide first whether that is fine. The track itself is never sent.

## Settings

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

## In another script

```python
from descent import Descent

picture = Descent("descent.json", "wide", 3840).frame(12.5)  # a Pillow image
```

Times before the start or after the end work too, which gives the extra frames a dissolve needs.
