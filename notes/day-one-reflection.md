# Looking back on Day 1

A look back at the first day of the bikepacking trip, from raw footage to three published posts. The other notes explain how each part was made. This one covers how the work went, what publishing taught us, and what should change in the specs before we build anything.

It covers one day of riding and one viewer.

## What we made

| Version | Length | Result |
|---|---|---|
| First cut | 2:23 | Preview approved without changes |
| Longer cut | 3:00 | Preview approved without changes; published on YouTube |
| Vertical cut | 1:21 | Published on Instagram, and suggested for Facebook |

Against the success criteria in [#1](https://github.com/cebartling/video-editing-2027/issues/1):

- **Shareable within two rounds of notes:** yes. One round of requests led from the first cut to the longer one.
- **2–3 minutes, no broken cuts:** yes.
- **Moment finding meets its targets:** still untested. The clips were chosen to fit a story, not by the method in #2.

## What worked

- **Looking at the whole day before choosing clips.** The timeline showed that the camera had missed the climb and the arrival, and that shaped everything after it.
- **Approving cheap things first.** Outline, then storyboard, then 1080p preview, then 4K. Nothing was rendered in 4K before it was approved.
- **Maps.** They began as a way to cover missing footage and became the heart of the video.
- **Plain files between steps.** The longer cut reused the survey, the joined route and the full song. The approved version was never touched.

## How it felt to the user

Nothing felt slow or tedious. What they liked most was that much of the work moved forward on the agent's suggestions, including the story. They credited that to all the data files and media from the day.

**The animated map was the biggest takeaway.** In the user's view it is what told the story.

**Their own time was about an hour and a half, two hours at most,** by their estimate. Most of their direction went into the map animation and its callouts.

**They never wanted to take over and edit something themselves.** Asking for another pass was enough. They noted that being comfortable with Claude Code may be part of that, so another user might feel differently.

What this means for the tool:

- **Build the video around the map.** Treat it as the thread that holds the story together, not as a way to fill gaps.
- **Make another pass easy.** Changing one callout should not mean redoing the rest. Hand-editing controls can wait.
- **Suggest first, then ask.** Offer a complete outline, storyboard or cut to react to, not a blank page or a long list of settings.
- **Collect everything at import.** The story came from combining ride files, photo times and places, drone clips and GoPro footage. No single source covered the day. Say what is missing and what it would add.
- **Do not lose this when building an app.** More controls could make the process slower than it is now.

## Where a person was needed

| Decision | Why the agent could not make it |
|---|---|
| Vocals or instrumental, and which song | It cannot hear music |
| Longer, with more names and callouts | Taste. The first cut was already approved |
| The final title | The user's own title was better: it names the whole trip, so it works for every day |
| Permission from the other rider | Only the user can ask |
| Posting | The user's accounts, and the user's call |

The tool should ask for these at the right moment and remember the answers.

## What publishing taught us

None of this was in the specs beforehand. Every problem was small, but each needed a person or a check to catch it.

- **Ask for permission early.** We were still waiting for the other rider's answer when the video was finished, and it was public before we had recorded one. Ask at import, when it is clear who is in the footage.
- **Keep the title and description apart.** The description file began with a draft title, which was pasted into YouTube along with the rest.
- **Order matters.** The other posts need the YouTube link, so YouTube goes first.
- **Each site needs its own text.** Links in Instagram captions cannot be clicked, so that caption points to the profile instead.
- **Write every post from one set of facts.** Two posts described the same dinner differently.
- **Make it obvious which file to upload.** The old and new 4K files sat side by side with similar names.
- **Check the live page.** Reading the public YouTube page confirmed the length, 4K, thumbnail and music credit. It also showed the extra title line and a default category.
- **Post from the computer.** All the files are already there.

## Changes to the specs

The issues were updated with these changes on December 24, 2026.

### [#1 Plan](https://github.com/cebartling/video-editing-2027/issues/1)

- Add an outline step before clips are chosen.
- Replace "nearest beat" with a beat list, with shot lengths in bars.
- Allow a song to be shortened at matching beats.
- Add a vertical version to the outputs.
- Let the length follow the story, up to about five minutes, in place of a fixed 2–3 minutes.

### [#2 Moments](https://github.com/cebartling/video-editing-2027/issues/2)

- Change the rule that gaps in the ride file are stops. A gap is a stop only if position and height barely changed.
- Label pushing the bike separately from riding.
- Check how much of the day the camera covered before spreading clips evenly.
- Keep the blind test. Two videos went well without it, but that does not show the method works.

### [#3 Drone and photos](https://github.com/cebartling/video-editing-2027/issues/3)

- Add Live Photos as short video clips.
- Take vertical video off the out-of-scope list.
- Let drone clips and photos appear as map callouts, as well as full screen.

### [#4 Workflow](https://github.com/cebartling/video-editing-2027/issues/4)

- **Import:** record who appears and whether they agreed to be published.
- **Maps:** add callouts that play video, place labels with rules for hiding them, and one line that continues from map to map.
- **Cut:** add quick stills at chosen times. They caught nearly every label problem before a render.
- **Versions:** let several versions share sources, each with its own shot list, beats and text. Mark one as the version to publish.
- **Publish:** make this its own step after Finish. It gathers the video, cover, title, description, credits and settings for each site. The user posts, then the tool checks the public page where it can and records the link.
- **Build order:** move map sequences up, right after the shot list and render command. They are now step C, and the beat list is step D.
- **App or review window:** this supports starting with a review window beside the agent. The user never wanted to edit by hand.
- **Trips:** share a title pattern, map style and permissions across days.

Survey, then shot list and render, should still come first. The maps depend on both.

## Plan for Day 2

The user's one change: **more photo and video callouts, and a slower pace.** Do not speed through the trip or its story. The video can be longer, four or five minutes at most.

- **Give callouts time.** Use the extra length to hold them longer, as well as to add more.
- **Plan the music early.** The Day 1 song was 3:10. Five minutes needs a longer song, or two that work together.
- **Vary the maps.** They filled over a third of the Day 1 video. More callouts will raise that, so watch whether they still feel fresh.

Also worth learning:

- **How long does it take?** Compare with the estimate of up to two hours for Day 1.
- **What carries over?** Anything reused from Day 1 without changes is a good candidate for the tool. Anything rewritten is not ready.
- **Can the blind test fit in?** Mark about 15 minutes of footage before seeing any suggestions.
