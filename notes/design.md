# Design: from ride folder to finished video

**Status:** Draft, not yet approved. No code has been written.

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
| **Review app** (SwiftUI, later) | Shows the work and records the creator's answers |

The four meet only through files in the ride's working folder. The review app never renders, and the tool never needs the app.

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

The scripts already use a shot list like this, and it worked. Three things change.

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
  "crop": null
}
```

1. **Each shot has a lasting `id`.** Today, rendered files are numbered by position, so adding a shot near the start renumbers everything after it.
2. **`why` says what the shot is for.** The review screens show it.
3. **Fixes such as `crop` are settings.** Today, cropping a helmet visor out of a shot means editing the render script.

`kind` is `gopro`, `drone`, `phone`, `photo`, `card` or `map`. Length is in beats, or in seconds where the music has no steady beat. The tool works out exact frames from `music.json` and never stores them by hand.

## Maps as settings

Maps were the most rewritten part of the widescreen video. Three types covered nearly everything:

| Type | What it does | Settings |
|---|---|---|
| **Overview** | Draws earlier days, then today | Start and end view, title, labels |
| **Follow** | Follows the rider along part of the route | Miles, zoom, callouts, labels |
| **Whole trip** | Draws every day as one line, with a picture for each | Pictures and their positions |

A callout is a source, a caption, a mile, and times in and out. The 3D view of a steep descent was made for one place and stays a one-off until a second video needs it.

**The vertical version** uses the same map settings with a second layout: its own view, label and callout positions. It has its own shorter shot list. This was the most rewritten script of all, so it will show whether the split between settings and drawing works.

## Commands

**Proposed.** Each reads and writes the files above and can be run again safely.

| Command | Result |
|---|---|
| `survey` | Lists the media, measures clock offsets, joins the route, reports gaps |
| `storyboard` | Makes the storyboard for review |
| `still` | Shows one moment of one shot, for checking labels |
| `preview` | Renders the 1080p version |
| `final` | Renders 4K, with nothing else running |
| `check` | Runs the automatic checks |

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

The old storyboard was a grid of small snapshots. A grid hides three things the creator needs: how long each shot lasts, how it moves, and why it is there.

**Proposed, before any app: a storyboard video.** Rough, low-resolution clips play in order, at their real length, with the music. Each shows its number, part of the story and purpose in large type. The creator can say "drop 14" or "stay longer on 20". This reuses the preview renderer and will show what the app needs.

**Proposed, in the app:** one large shot at a time, with a strip for moving around.

```text
+--------------------------------------------------+
|  3 of 8: The valley                 Shot 28 / 46 |
|                                                  |
|            [ the clip, playing, large ]          |
|                                                  |
|  The rider and the whole valley        5.7 sec   |
|  Why: first sight of the valley                  |
|  Caption: "The valley"                           |
|                                                  |
|  [ Keep ]  [ Drop ]  [ Longer ]  [ Shorter ]     |
|  Note: ________________________________________  |
|--------------------------------------------------|
|  Part 1 ===|Part 2 =====|Part 3 ==*=====|Part 4  |
+--------------------------------------------------+
```

The strip is drawn to scale, so a long part looks long.

## Reviewing moments

The same screen, with a different list. Each suggested moment plays as a short loop with its time, its place on the route and the reason it was suggested. The answers are keep, reject or adjust the start and end.

- Moments from the same place are grouped, so the creator picks one instead of judging near-copies.
- Suspected crashes come first and are never hidden.
- How moments are suggested is still open in [#2](https://github.com/cebartling/video-editing-2027/issues/2). This screen works either way.

## What the app writes

The app never changes the shot list. It only adds answers to `review.json`, and the agent turns them into changes:

```json
{ "step": "storyboard", "shot": "overlook", "answer": "longer", "note": "Let the view sink in" }
```

This keeps a record of what was asked for and leaves one writer for each file.

## Order of work

**Proposed.** Each step is useful without the next one.

1. **Shot list and rendering.** Rebuild one finished day from settings files and compare it with the published version.
2. **Storyboard video.** Use it on the complete trip video.
3. **Maps from settings.** Rebuild two different days with the same code.
4. **Vertical version** from the same settings.
5. **Review app,** once the storyboard video has shown what is still missing.

Steps 1 and 3 have a clear test: the finished videos already exist, so the new version should match them.

## Risks

- **One trip, one creator.** Five videos share a place, two riders and a style. A different ride may need things this design lacks.
- **Building too early.** The scripts work. If the next ride can be made by changing a few settings in them, a bigger tool may not be worth it.
- **More controls, slower work.** The creator liked that the agent did most of it. The app should ask for answers, not hand over the work.

## Questions for the creator

1. What made the snapshots hard to read: size, number, or not knowing what each was for?
2. How long is too long for a 4K render that runs unattended?
3. Should review happen on the Mac only, or also on an iPad?
4. Is the complete trip video the right first test?

## Changes this would make to the issues

| Issue | Change |
|---|---|
| [#1](https://github.com/cebartling/video-editing-2027/issues/1) | Python in place of a Swift library. The creator suggests songs; the tool still does not |
| [#2](https://github.com/cebartling/video-editing-2027/issues/2) | Review moments as playing clips, not stills |
| [#3](https://github.com/cebartling/video-editing-2027/issues/3) | None |
| [#4](https://github.com/cebartling/video-editing-2027/issues/4) | Storyboard as a video first, then the review app. Point to this design for file formats |
