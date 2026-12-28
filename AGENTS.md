# Instructions for coding agents

This repository holds the tools for turning a mountain bike ride into a video. You do most of the work with them. The creator describes the day, chooses the music, approves each step and publishes.

Read a tool's README before using it. The commands and settings are there, not here.

## Making a video

Work in this order. **Stop for the creator's approval where it says so,** because each step costs more to redo than the one before.

| Step | Tool | Stop for |
|---|---|---|
| 1. Survey the ride | [ride-survey](tools/ride-survey/README.md): `measure`, then `sheets` | Answers about the day, and whether everyone in the footage agrees to be published |
| 2. Find the best footage | [footage-marker](tools/footage-marker/README.md) for highlights, then [ride-survey](tools/ride-survey/README.md#suggesting-moments) `moments` | Highlights first, then a like or don't like for each suggested clip |
| 3. Write the outline | [ride-survey](tools/ride-survey/README.md#the-outline) `outline` | **Approval** |
| 4. Prepare the music | [song-edit](tools/song-edit/README.md) | The song or feeling, then **approval by ear** of every join |
| 5. Make the storyboard | [storyboard-prep](tools/storyboard-prep/README.md), then [storyboard-viewer](tools/storyboard-viewer/README.md) | **Approval** |
| 6. Draw the maps | [maps](tools/maps/README.md) | Permission to download terrain for a new area |
| 7. Render the 1080p preview | [ride-video](tools/ride-video/README.md) `sheet`, `video`, then `check.py` | **Approval** |
| 8. Render the 4K version, with nothing else running | [maps](tools/maps/README.md) and [ride-video](tools/ride-video/README.md) with `--width 3840`, then `check.py` against the preview | |
| 9. Make the upright version | [maps](tools/maps/README.md#upright-maps) and [ride-video](tools/ride-video/README.md) | **Approval** |
| 10. Prepare the posts | None: write the files by hand | The creator reads them and posts |

- **Suggest something complete, then ask.** Offer a whole outline or storyboard to react to, not a blank page or a list of options. For music, ask first.
- Ask about music early, because the length of the song shapes the video.
- Ask what mattered that day. It often cannot be seen in the footage.
- You cannot hear music or watch a video play. Say so, and leave those judgments to the creator.
- Let the creator mark highlights before they see any suggestions, so the suggestions can be tested against them.

## Privacy

**This repository is public.**

- Footage, ride files, routes, settings, reports and working folders stay with the ride. Never commit them.
- Keep exact places, people's names and paths on the creator's computer out of code, tests, commits and issues. Use made-up rides in examples.
- Never send a track to an outside service. For terrain, request a padded, rounded area, and ask first.
- Do not read Strava data or files exported from Strava. Use the FIT file from the bike computer.

## Rules for every video

- Never change source footage.
- Build the video around an animated map. The active route is orange with a white outline, and earlier days are faded. Ask before changing this look.
- Take heights from the USGS, not the bike computer.
- The title always shows the date of the ride.
- Every description, caption and post says the year of the ride.
- No motor vehicles or haze in clips, unless the creator asks for them.
- Only the creator can reject a suspected crash.
- Quote the creator's exact words, and never add feelings they did not mention.
- Use only music licensed for where the video will be posted, and keep the credit.
- Every YouTube video gets a title, a description and a tags file. The tags are separated by commas, 500 characters at most.
- YouTube goes first, because the other posts need its link. Suggest a playlist when several videos belong together.

## Easy mistakes

- **Close the storyboard viewer before opening the same folder again.** Each window saves all its answers, so an old one can overwrite newer ones. The same goes for the footage marker.
- Do not edit `review.json` or `marks.json` while its app is open.
- The creator may be using an open app. To try something out, use a copy of the folder.
- `just viewer::open` and `just marker::open` need full paths.
- Small stills hide haze and distant vehicles. Look at larger ones when unsure.
- In the footage marker, no mark means that the creator has not said, not that the footage is bad.

## Working on the code

- Write a failing test first, then the code, for every change.
- Run `just check` before merging. It tests and lints every tool.
- Use a short local branch, merge it into `main` and push. There are no pull requests. Notes can go straight to `main`.
- Python for tools, and Swift with SwiftUI for anything with a window. See the [decisions](notes/decisions/README.md) and the [design](notes/design.md).
- Tools share plain files, and never change their sources. Settings live in a file beside the ride.
- Plans and specs live in [GitHub Issues](https://github.com/cebartling/video-editing-2027/issues), not in new files here.
- When a tool changes, update its README. When the order of work or a rule changes, update this file.
- Write notes and READMEs in plain words and short sentences.
