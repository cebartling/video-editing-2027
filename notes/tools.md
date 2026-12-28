# Tools used to make the videos

What is installed, what each tool does, and the data and services behind the videos. Versions are from December 24, 2026.

This is about the software and data underneath. For this project's own tools, see the [list in the README](../README.md#from-ride-to-video), and [AGENTS.md](../AGENTS.md) for the order they are used in.

The first videos were made with throwaway Python scripts that called ffmpeg, kept with the footage. Most of those scripts have since become the tools in this repository.

## At a glance

| Step | Tools |
|---|---|
| Read ride files and camera data | ffmpeg, fitdecode, a small GPMF reader, Pillow |
| Review footage | ffmpeg, Pillow |
| Choose and shorten music | ffmpeg, NumPy, whisper.cpp |
| Build maps | Rasterio, NumPy, Pillow, USGS data |
| Render and assemble | ffmpeg, Pillow, NumPy |
| Check the result | ffmpeg, ffprobe, looking at stills |

## Command-line tools

| Tool | Version | Used for |
|---|---|---|
| [ffmpeg](https://ffmpeg.org/) | 9.1 | Decoding, trimming, scaling, dissolves, audio, encoding and checks |
| ffprobe | 9.1 | Durations, formats, frame rates and frame counts |
| [uv](https://docs.astral.sh/uv/) | 0.14.0 | The Python environment and packages |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp) | 1.9.6 | Local transcripts of songs with vocals, using the `small.en` model |
| `sips` | Part of macOS | Converting iPhone HEIC photos to JPEG |
| curl | Part of macOS | Downloading the place-name file |
| Git and [GitHub CLI](https://cli.github.com/) | | Notes in this repo, and plans in its issues |

Everything runs on an M3 Max with macOS 27.2.1.

### The parts of ffmpeg that matter

- **Decoding:** `-hwaccel videotoolbox` for the GoPro and drone files.
- **Dissolves:** `xfade`, with 12 frames centered on each cut.
- **Intermediate files:** `prores_ks`, ProRes 422 HQ.
- **Final files:** `hevc_videotoolbox`, 10-bit HEVC. The `hevc_metadata` bitstream filter adds the color tags the encoder leaves out.
- **Checks:** `ebur128` for loudness, `ssim` to compare a re-render with the approved version, `blackdetect` and `freezedetect` for faults, and `tile` for contact sheets.

## Python

Python 3.15.3, with four packages installed on purpose:

| Package | Version | Used for |
|---|---|---|
| [NumPy](https://numpy.org/) | 2.5.5 | Beat tracking, route math, terrain shading, camera motion |
| [Pillow](https://python-pillow.org/) | 13.0.0 | Drawing every map frame, photo moves, text, contact sheets, photo locations |
| [Rasterio](https://rasterio.readthedocs.io/) | 1.5.2 | Reading only the needed area of large elevation files over the web |
| [fitdecode](https://github.com/polyvertex/fitdecode) | 0.11.0 | Reading FIT files from the bike computer |

The rest is the standard library. `multiprocessing` draws map frames on several cores, and `subprocess` runs ffmpeg.

## Written for this project

Two Mac apps in SwiftUI, and Python programs that can be run on their own:

- **Footage marker:** marks the good, best and bad parts of recordings, frame by frame. It is in [tools/footage-marker](../tools/footage-marker/README.md).
- **Storyboard viewer:** plays a storyboard or suggested clips, and records what the creator likes. It is in [tools/storyboard-viewer](../tools/storyboard-viewer/README.md), and [tools/storyboard-prep](../tools/storyboard-prep/README.md) makes its small clips.
- **Clip suggestions and outline check:** parts of the [ride survey](../tools/ride-survey/README.md#suggesting-moments).
- **GPMF reader:** acceleration and GPS from the GoPro telemetry track. It is part of the [ride survey](../tools/ride-survey/README.md).
- **Ride survey:** puts every source on one timeline, measures the camera's clock error, and finds stops, missing stretches and hard hits. It is in [tools/ride-survey](../tools/ride-survey/README.md).
- **Clip previews:** three frames of each moment that might be used, with its speed. They are part of the [ride survey](../tools/ride-survey/README.md#previews-of-moments).
- **Route joiner:** fills gaps in the ride recording from the planned route. It is in [tools/ride-survey](../tools/ride-survey/README.md).
- **Place finder:** where each clip and photo sits along the route.
- **Beat tracker and song editor:** follows a drifting tempo, finds matching beats and joins them. They are in [tools/song-edit](../tools/song-edit/README.md).
- **Map renderer:** relief, labels, the moving dot, the elevation profile, and callouts that hold photos or video. It is in [tools/maps](../tools/maps/README.md).
- **3D descent renderer:** a moving camera over a hillside, drawn from lidar heights. See [how it works](how-the-3d-descent-works.md).
- **Clip renderer and assembler:** cut to exact frame counts, then join with dissolves and music. It is in [tools/ride-video](../tools/ride-video/README.md), which makes the widescreen and the upright video, and checks a finished one.
- **Helmet tracker:** follows the rider by color for vertical crops. It is in [tools/ride-video](../tools/ride-video/README.md#following-a-rider), and only knows red.

## Data and services

| Source | Used for | Terms |
|---|---|---|
| [USGS 3D Elevation Program](https://www.usgs.gov/3d-elevation-program), 1/3 arc-second | Map relief | Public domain; credited on screen |
| USGS 3D Elevation Program, 1 m lidar | The 3D descent | Public domain; credited on screen |
| [USGS Geographic Names](https://www.usgs.gov/us-board-on-geographic-names/download-gnis-data) | Peaks, passes, creeks and towns | Public domain; credited on screen |
| U.S. Forest Service pages and trail signs | Names missing from the USGS file | Used to confirm names only |
| [Free Music Archive](https://freemusicarchive.org/) and artists' own sites | Music | Check the license on every song |

**Privacy:** place names come from one file for the whole state, so the download does not reveal the ride. Elevation requests do show the general area, so ask first, pad and round the area, and never send the track.

**Fonts:** DIN Condensed Bold and DIN Alternate Bold, which come with macOS. Give the font file's path, not its name.

## Claude Code

[Claude Code](https://claude.com/claude-code) writes and runs the scripts, looks at stills and contact sheets, suggests the edit, and searches the web to confirm place names.

It cannot hear music or watch a video play. It works from measurements and still frames. A person picks the song, checks that joins sound right, and approves a storyboard or 1080p preview before the 4K render.

## Source equipment

| Device | Files |
|---|---|
| GoPro HERO11 Black | HEVC video with a GPMF telemetry track |
| DJI Neo 2 | 4K video |
| iPhone | HEIC photos and Live Photo clips |
| Hammerhead Karoo | FIT ride files and the GPX planned route |
