# Looking back on five days

The bikepacking trip is now five videos, one for each day. This follows [the Day 1 reflection](day-one-reflection.md) and asks what held up, what changed, and what to build. The choices that came out of it are in [decisions](decisions/README.md).

It covers one trip and one creator.

## What we made

| Day | Length | Songs |
|---|---|---|
| 1 | 3:00 | 1 |
| 2 | 4:42 | 2 |
| 3 | 4:32 | 2 |
| 4 | 3:57 | 2 |
| 5 | 5:22 | 3 |

Each day also has a 4K version, a vertical version, a thumbnail and text for each site. Days 1 and 2 are published.

## What held up

- **The order of work.** Survey, outline, storyboard, preview, 4K, vertical, posts. It did not change after Day 1.
- **The map as the thread.** Each day adds to the same map, with earlier days faded. The last video ends with the whole trip as one line.
- **The creator's own words.** Written answers to a few questions about the day gave the story and the best captions.

## What did not

- **The storyboards were hard to read.** They were sheets of small snapshots in two columns. The creator could not follow how they flowed: the numbers ran down one column and then the other, and each clip appeared as three pictures. Approving the storyboard is one of the main checks. This is the strongest reason for a user interface.
- **Music was led from the wrong side.** The agent made shortlists by measuring songs, but it cannot hear them. The best music choice came when the creator described the feeling they wanted for one section.
- **The look drifted.** The active route changed color on one day without anyone asking for it. The creator caught it in the preview.
- **A caption did not match its picture.** It said pavement over a photo of gravel. The creator caught that too.
- **The bike computer's heights drifted,** by up to about 90 m in a day.
- **Two renders at once stalled the computer.** The 4K render now runs alone.

## What carried over

Day 1 asked which parts could be reused without changes. This compares the Day 4 and Day 5 scripts, counting lines removed plus lines added:

| Script | Lines that differ |
|---|---|
| Terrain download, preview checks | 0 |
| Joining, terrain drawing, clip rendering | 2–5 each |
| Song edit, shot list | 34–35 each |
| Maps | 98 |
| Vertical version | 155 |

- **Ready for the tool:** terrain, clip rendering, joining and checks.
- **Different every day, as they should be:** the song edit and the shot list.
- **Not ready:** maps and the vertical version. Their settings are mixed in with the drawing code, so each day meant editing the code. Moving those settings into a file is the most useful next step.

## Still open

- **Finding moments ([#2](https://github.com/cebartling/video-editing-2027/issues/2)).** The blind test has not been done. All five videos were built from an outline. The creator does want a better way to review moments, so the open question is how they are suggested, not whether they are reviewed.
- **How slow is too slow?** No limit has been set for when Python should give way to Swift.
- **The complete trip video.** It will show whether separate days can be joined without redoing them.
