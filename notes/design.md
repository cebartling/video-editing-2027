# Design: from ride folder to finished video

**Status:** Draft. The [ride survey](../tools/ride-survey/README.md), the [storyboard viewer](../tools/storyboard-viewer/README.md), the [maps](../tools/maps/README.md), the [song edits](../tools/song-edit/README.md) and the [widescreen and vertical videos](../tools/ride-video/README.md) are built. The rest is not approved yet.

This describes a tool that does what the scripts for five trip videos did, without rewriting them for each ride. The reasons are in [the trip reflection](trip-reflection.md) and [decisions](decisions/README.md). Points marked **Proposed** are suggestions that nobody has agreed to yet.

## Goals

- A new ride needs new settings, not new code.
- Changing one shot redoes only that shot and the final join.
- The creator can tell what they are approving at a glance.

**Not goals:** editing by hand on a timeline, choosing music, posting to sites, or replacing the agent's part in shaping the story.

## Who does what

| Part | Does |
|---|---|
| **Creator** | Describes the day, suggests music, approves each step, publishes |
| **Agent** | Proposes the outline and shots, writes the settings files |
| **Tool** (Python) | Measures, renders and checks. Makes no creative choices |
| **Viewer** (SwiftUI) | Shows the work and records the creator's answers |

The agent writes the outline, and the [ride survey](../tools/ride-survey/README.md#the-outline) checks it: what each part has to work with, and what no part covers. The survey does not draft the parts itself. On two finished videos, the longest stops did not reliably show where the parts of the story began.

The four meet only through files in the ride's working folder. The viewer never renders, and the tool never needs the viewer.

## The working folder

```text
work/
  ride.json        camera offsets, joined route, people and permissions
  shots.json       the video, shot by shot
  music.json       songs, edits, beats, credits
  maps.json        one entry for each map shot
  review.json      the creator's answers
  segments/        one rendered file per shot
  checks/          results of the automatic checks
```

Map style (colors, fonts, line widths) lives outside the ride, in one shared file, so it stays the same from day to day.

## The shot list

The scripts already use a shot list like this, and it worked. Four things change.

```json
{
  "id": "overlook",
  "part": "The valley",
  "kind": "gopro",
  "source": "GX010800",
  "start": 37.0,
  "length": { "beats": 8 },
  "title": "The rider and the whole valley",
  "why": "First sight of the valley",
  "caption": "The valley",
  "crop": null,
  "alternatives": ["overlook-photo", "valley-ride"]
}
```

1. **Each shot has a lasting `id`.** Today, rendered files are numbered by position, so adding a shot near the start renumbers everything after it.
2. **`why` says what the shot is for.** The review screens show it.
3. **Fixes such as `crop` are settings.** Today, cropping a helmet visor out of a shot means editing the render script.
4. **`alternatives` lists other choices,** so the viewer has something to offer. Each has its own entry with a source and start time.

`kind` is `gopro`, `drone`, `phone`, `photo`, `card` or `map`. Length is in beats, or in seconds where the music has no steady beat. The tool works out exact frames from `music.json` and never stores them by hand.

## Maps as settings

Maps were the most rewritten part of the widescreen video. Three types covered nearly everything:

| Type | What it does | Settings |
|---|---|---|
| **Overview** | Draws earlier days, then today | Start and end view, title, labels |
| **Follow** | Follows the rider along part of the route | Miles, zoom, callouts, labels |
| **Whole trip** | Draws every day as one line, with a picture for each | Pictures and their positions |

A callout is a source, a caption, a mile, and times in and out. The [3D view of a steep descent](how-the-3d-descent-works.md) was made for one place. It is now [a tool](../tools/maps/README.md#the-3d-descent) with its own settings file, but it has not been tried on a second place.

These three types are built, and a short map of one day for a trip video, in [tools/maps](../tools/maps/README.md). The settings file there differs a little from the `maps.json` sketched above: it also holds the ride's routes and place names.

**The vertical version** has its maps, which use the same settings with a second layout: their own views, timing and callouts.

## The widescreen and vertical videos

Both are built, in [tools/ride-video](../tools/ride-video/README.md). One tool makes them, with a layout for each shape. The vertical video has its own shorter shot list, crops, captions, title and cover, so each video has its own settings file. That file differs from `shots.json` above: it also says where the song and its beats are. The tool uses finished maps and a finished song.

## The music

This is built, in [tools/song-edit](../tools/song-edit/README.md). It finds the beats, suggests where a song can be shortened, and joins songs into one soundtrack from a settings file. The settings differ from the `music.json` sketched above: they do not hold credits, so those are still kept in a separate note. The creator still chooses the music and approves every join by ear.

## Commands

**Proposed.** Each reads and writes the files above and can be run again safely.

| Command | Result |
|---|---|
| `survey` | Lists the media, measures clock offsets, joins the route, reports gaps |
| `storyboard` | Makes small, fast copies of every shot and alternative for the viewer |
| `still` | Shows one moment of one shot, for checking labels |
| `preview` | Renders the 1080p version |
| `final` | Renders 4K, with nothing else running |
| `check` | Runs the automatic checks |

`preview`, `final` and part of `check` are built, in [tools/ride-video](../tools/ride-video/README.md). `survey` is built, in [tools/ride-survey](../tools/ride-survey/README.md). It also fills gaps in the ride from a planned route.

A shot is rendered again only if its settings, source or shared style changed.

## Automatic checks

| Check | Catches |
|---|---|
| Frame count, for each shot and the whole video | Short or missing clips |
| Loudness and peak | Sound too quiet, or distorted |
| Black frames | Broken joins |
| 4K against the approved preview: same sound, similar picture | A final version that differs from what was approved |
| Every map uses the shared style | The route changing color |
| Heights come from USGS | Wrong numbers in captions |
| Every song has a source, license and credit | Missing credits |

Three problems still need a person or an agent to look: captions that do not match the picture, labels that overlap, and anything about how the music feels.

## Reviewing the storyboard

The old storyboard was a grid of small snapshots, and the creator could not follow how it flowed:

- **The order was unclear.** Numbers ran down the left column, then started again at the top of the right one, so shot 1 sat beside shot 13.
- **One clip looked like three shots.** Each video clip was shown as three stills in a row.
- **There was nothing to choose between.** It showed only the picked shots, so "I don't like this one" had no next step.

The creator asked for an interactive viewer: say which images they like and which they do not, and have those answers lead to the right video and photos.

**The viewer** has two ways to look at the same storyboard:

- **Play** runs the whole storyboard like the finished video.
- **Choose** stops on one shot, to judge it and see the alternatives.

### Play

The creator asked to see the storyboard animated, the way it will progress in the video. Play shows every shot at its planned length, with the dissolves, captions and music.

- **Like or dislike while it plays.** One key marks the current shot and playback carries on. Pausing opens that shot in Choose.
- **Changes show at once.** After swapping a shot, play again from just before it. Nothing has to be rendered, because the viewer plays the small copies one after another.
- **Maps are rough.** A simple version draws the route and shows the callouts at the right times. Maps are the slowest thing to render, so the full look waits for the preview.
- **Music is optional.** If no song is chosen yet, it plays silently at the planned lengths.

This does not replace the 1080p preview, which still checks the real picture, maps, labels and sound.

### Choose

One large shot at a time, in the order of the video:

```text
+--------------------------------------------------+
|  Part 3 of 8: The valley            Shot 28 / 46 |
|                                                  |
|            [ the clip, playing, large ]          |
|                                                  |
|  The rider and the whole valley        5.7 sec   |
|  Why: first sight of the valley                  |
|                                                  |
|     [ Like ]     [ Don't like ]     [ Note ]     |
|                                                  |
|  Instead:  [ photo ]  [ clip ]  [ clip ]         |
|--------------------------------------------------|
|  < previous   Part 1 | Part 2 | PART 3   next >  |
+--------------------------------------------------+
```

- **One order only.** Shots move left to right, and nothing wraps into a second column.
- **Clips play.** A photo is a photo, and a clip is one moving picture.
- **Alternatives are on screen.** Each shot comes with a few others from about the same time and place. Choosing one replaces the shot.
- **Keyboard first.** Like, don't like, next and previous are single keys, so a full storyboard takes a few minutes.

### Feeding the answers back

1. The creator plays the storyboard and marks shots, then goes through the ones they did not like. Each answer is saved to `review.json` straight away.
2. The agent keeps what was liked, swaps in chosen alternatives, and looks for new clips or photos where nothing was right.
3. The next round shows **only the shots that changed**, each played with its neighbors.
4. When every shot is liked, the preview is rendered.

"Don't like" can carry a reason, such as *dull*, *too similar*, *bad picture* or *wrong moment*. The reason decides what to look for next. A disliked shot is not offered again for that ride.

Likes and dislikes from several rides could later guide the first suggestions. That is not part of the first version.

## Reviewing moments

The same screen, with a different list. Each suggested moment plays as a short loop with its time, its place on the route and the reason it was suggested. The answers are like, don't like, or adjust the start and end.

- Moments from the same place are grouped, so the creator picks one instead of judging near-copies.
- Suspected crashes come first and are never hidden.
- To mark whole recordings by hand, without any suggestions, use the [footage marker](../tools/footage-marker/README.md).
- The [ride survey](../tools/ride-survey/README.md#suggesting-moments) suggests the moments, and the viewer already plays them. It cannot adjust the start and end or group moments by place yet. On a second ride the creator kept 59 of 60 suggested clips, but the clips missed most of the parts they had marked as highlights. The survey now favors bumpy riding, which should help, but that needs a test on another ride.

## What the viewer writes

The viewer never changes the shot list. It only writes `review.json`, and the agent turns the answers into changes. For each shot it holds the clip to use, a note, and an opinion of every clip that was judged. The format is in the [viewer's README](../tools/storyboard-viewer/README.md#what-it-writes).

This keeps a record of what was asked for and leaves one writer for each file.

## Order of work

**Proposed.** Each step is useful without the next one.

1. **Viewer.** Start with the shots of one finished day, then use it for real on the complete trip video.
2. **Shot list and rendering.** Rebuild one finished day from settings files and compare it with the published version. Done for two finished videos.
3. **Maps from settings.** Rebuild two different days with the same code. Done for Days 4 and 5.
4. **Vertical version.** Done, with its own settings file. Checked by rebuilding two finished videos.
5. **Reviewing moments** in the same viewer.

The viewer comes first because the storyboard was the one step that did not work. It needs only a shot list, small copies of the clips and rough maps, so it does not have to wait for the rest. Build Choose and Play together, but start Play with straight cuts, then add dissolves, music and maps. All of these are done.

Steps 2 and 3 have a clear test: the finished videos already exist, so the new version should match them.

## Risks

- **One trip, one creator.** Five videos share a place, two riders and a style. A different ride may need things this design lacks.
- **Building too early.** The scripts work. If the next ride can be made by changing a few settings in them, a bigger tool may not be worth it.
- **More controls, slower work.** The creator liked that the agent did most of it. The viewer should ask for answers, not hand over the work.

## Questions for the creator

1. How long is too long for a 4K render that runs unattended?
2. Should review happen on the Mac only, or also on an iPad?
