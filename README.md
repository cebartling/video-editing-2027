# video-editing-2027

Tools for turning a day of mountain biking into a finished video. They take a folder of GoPro, drone and phone footage, plus the ride file from the bike computer, and help make a 4K video for YouTube and an upright one for Reels. An animated map of the ride carries the story.

There are two Mac apps for looking at footage and deciding what is good, and Python programs that measure, draw and render. The work is shared between three parts:

- **The creator** describes the day, chooses the music, approves each step and publishes.
- **A coding agent**, such as Claude Code, suggests the story and the shots, and runs the tools.
- **The tools** do the measuring and rendering. They make no creative choices.

![The Footage Marker window: recordings on the left, the video, and a timeline with one good part and three highlights](tools/footage-marker/documentation/images/footage-marker-001.jpg)

*Footage Marker: step through each recording and mark the good parts, the highlights and the parts to leave out.*

![The Storyboard Viewer window: the video, the playback and rating buttons below it, and a strip of shots colored by rating](tools/storyboard-viewer/documentation/images/storyboard-viewer-001.jpg)

*Storyboard Viewer: play the shots in order and rate the ones you like.*

## From ride to video

| Step | Tool | What it does |
|---|---|---|
| 1. See what was recorded | [ride-survey](tools/ride-survey/README.md) | Puts the day's clips, photos and ride files on one timeline, and shows what they cover |
| 2. Find the best footage | [footage-marker](tools/footage-marker/README.md), a Mac app | Marks the good, best and bad parts of recordings, frame by frame |
| | [ride-survey](tools/ride-survey/README.md#suggesting-moments) | Suggests clips from the whole ride |
| 3. Outline the story | [ride-survey](tools/ride-survey/README.md#the-outline) | Checks the outline against what was recorded |
| 4. Prepare the music | [song-edit](tools/song-edit/README.md) | Finds the beats of a song, and cuts and joins songs into one soundtrack |
| 5. Review a storyboard | [storyboard-prep](tools/storyboard-prep/README.md) | Makes small copies of the clips and photos |
| | [storyboard-viewer](tools/storyboard-viewer/README.md), a Mac app | Plays the shots in order, and records which ones the creator likes |
| 6. Draw the maps | [maps](tools/maps/README.md) | Draws animated maps of the ride, and a 3D view of a steep descent |
| 7. Make the videos | [ride-video](tools/ride-video/README.md) | Renders the widescreen and upright videos from a shot list, a song and maps, then checks them |

The cheap steps come first, and the creator approves each one before the slow 4K render. [AGENTS.md](AGENTS.md) has the full order of work, where to stop for approval, and the rules for coding agents.

## Getting started

You need a Mac with:

- [just](https://just.systems/), [uv](https://docs.astral.sh/uv/) and [ffmpeg](https://ffmpeg.org/)
- macOS 26 or later and Swift, for the two apps
- SwiftFormat and SwiftLint, only to run every check

```sh
just          # list the commands
just check    # test and lint every tool
```

Start with the [ride survey](tools/ride-survey/README.md). Each tool's README has its commands and settings.

## Good to know

- **Source footage is never changed.** The tools share plain files, kept in a working folder beside the ride.
- **No rides are in this repository.** Footage, routes and settings stay with the ride, because they show where and when someone rode.
- **The maps only cover the United States.** The ground comes from the U.S. Geological Survey.
- **The tools do not post anything.** The creator publishes the videos.
- This is a personal project, built around one rider's cameras and way of working. The plans are in [GitHub Issues](https://github.com/cebartling/video-editing-2027/issues).

## Notes

- [Design](notes/design.md) and [decisions](notes/decisions/README.md)
- [Looking back on five days](notes/trip-reflection.md)
- [Notes from the first highlight video](notes/first-highlight-video.md)
- [Notes from surveying a second ride](notes/second-ride-survey.md)
- [Notes from the second highlight video](notes/second-highlight-video.md)
- [Notes from the longer cut](notes/longer-cut.md)
- [How the animated maps work](notes/how-the-maps-work.md)
- [How the 3D descent works](notes/how-the-3d-descent-works.md)
- [Looking back on Day 1, and what changed in the specs](notes/day-one-reflection.md)
- [Tools used to make the videos](notes/tools.md)

## License

[MIT](LICENSE)
