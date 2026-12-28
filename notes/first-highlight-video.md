# Notes from the first highlight video

What we learned making a two-minute highlight video from one mountain bike ride, using throwaway scripts and ffmpeg. The plan and specs live in the issues; these notes hold the working details behind them.

- [#1 Plan](https://github.com/cebartling/video-editing-2027/issues/1)
- [#2 Finding and recording moments](https://github.com/cebartling/video-editing-2027/issues/2)
- [#3 Drone footage and photos](https://github.com/cebartling/video-editing-2027/issues/3)

This is evidence from one ride and one viewer. Treat the numbers as starting defaults, not settled rules.

## Source material

| Source | Format | Notes |
|---|---|---|
| GoPro HERO11 Black, chest mount | 5312×2988 HEVC 10-bit, 23.976 fps | 35 recordings, 138 minutes |
| DJI Neo 2 | 3840×2160 8-bit, 29.97 fps | 17 clips, about 14 minutes |
| iPhone | 4:3 photos, up to 5712×4284 | 37 photos |
| Hammerhead Karoo | FIT file | Riding time |

## Finding moments

- **Riding time comes from the FIT file.** Gaps in the record are auto-pauses. It lined up with the GoPro's GPS with no lag and a median distance of 2.9 m.
- **The GoPro clock was about 25 seconds fast.** Correct for clock offset before matching sources.
- **GoPro GPS is unreliable on its own.** It had no fix 55% of the time and a good fix only 22% of the time.
- **The accelerometer finds crashes.** The crash peaked at 12.4 g and ranked first of 8,280 seconds. The next highest peak in another recording was 5.1 g, from handling the bike on foot, so a person still has to confirm.
- **Motion data does not find "the best riding".** Among moving footage, speed and roughness were only slightly better than chance (AUC 0.63 and 0.57).
- **AI-chosen clips did not clearly beat random riding time.** Paired clips scored 7.5 of 12, and two 60-second cuts showed "no real difference". That is why #2 uses evenly spread clips and AI only to reject bad ones.
- **Drone times:** use the UTC `creation_time`, not the local time in the filename.

## Editing recipe

- Clips of 4–5 seconds, in ride order. Never end on a crash; show riding afterwards.
- Cut on downbeats. With tempo `bpm` in 4/4, one bar is `240 / bpm` seconds. At 155 BPM, three bars is 4.65 s.
- Half-second (12-frame) dissolves centered on the downbeat, with one straight cut into the crash.
- Put a chosen moment on a downbeat by working backwards: `in point = moment − bars × bar length`.
- Scenic shots over the song's intro; riding starts when the full band comes in.
- Open with a title still: trail name and date over a photo with open sky.
- No original sound. Music at about -14 LUFS with a fade at the end.

### Finding the downbeat

The tempo tag in the music file was right, but the strongest onsets fell on the snare, not on beat one. What worked was splitting the audio into low and high bands, folding the onsets over one bar, placing the snare on beats 2 and 4, then using the phrase start and the band's entry to pick beat one.

## Rendering details

- **Frame rates:** output at 23.976 fps. Drone footage at 80% speed maps one source frame to one output frame, so nothing is dropped or repeated.
- **Plan in frames, not seconds.** Round each cut to a frame, give each clip 6 extra frames on each side of a dissolve, and check the total before encoding.
- **Photos:** crop 4:3 to 16:9 with a chosen vertical position for each photo. Enlarge the photo before a slow zoom, or the zoom visibly jitters.
- **4K:** ProRes 422 HQ intermediates, then 10-bit HEVC at 90 Mbps. A two-minute video rendered in about 75 seconds on an M3 Max.
- **Color tags:** the hardware HEVC encoder left out the transfer and primaries tags. The `hevc_metadata` bitstream filter adds them.
- **Fonts:** asking ffmpeg for a font by name silently fell back to another one. Give it a font file path.
- **Checking a re-render:** compare it with the approved version frame by frame (SSIM), so an edit that should not have changed is shown not to have changed.

## Vertical version

- 45 seconds at 1080×1920, made from the originals rather than the finished video. Two-bar clips, about 3 seconds each.
- **Drone shots:** follow the rider. Finding the red helmet by color and fitting a smooth curve to its position kept the crop within about 1% of the frame. This depends on a distinctive helmet color; a general tool would need Vision or similar. It is now [`follow.py`](../tools/ride-video/README.md#following-a-rider).
- **GoPro shots:** a fixed crop near the center works, since the handlebars and trail stay there.
- Text needs its own layout. A title sized for 16:9 does not fit.

## Music licensing

- Use plain CC BY. ND does not allow setting the music to video, NC limits commercial use, and SA adds share-alike terms.
- Check the license on the track's own page, and save a copy of that page with the project.
- Keep the credit with every published version, including a note that the music was trimmed and faded.
- Automated copyright claims can still happen. The saved license page is the evidence for a dispute.

## What the tool needs

- A shot list as the input to rendering: source, in point, length in bars, transition, crop.
- Tempo, downbeat and band-entry detection, with a way for the user to correct it.
- Moments that can be pinned to a downbeat.
- Rider tracking for vertical crops.
- Output presets: 4K, 1080p for sharing, and vertical.
- Checks on the finished file: length, frame count, loudness, color tags, and stills from every shot.
- Finished renders, shot lists and music records kept together, so a video can be rebuilt later.

## Still open

- Does this work on a second ride we have not studied?
- Wrap GoPro's C `gpmf-parser`, or write a small Swift parser?
- Individual choices (dissolves, straight cut into the crash, 80% drone speed, number of photos) were liked as a whole but not tested separately.
