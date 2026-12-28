"""Find every beat of a song, the likely start of a bar, and places where a section can be left out."""
from dataclasses import dataclass

import numpy as np

from audio import SongError

RATE = 22050
STEP = 128  # samples between measurements of the sound
WINDOW = 1024
FRAMES_PER_SECOND = RATE / STEP
LOW, HIGH = 55, 2000  # the notes compared, in Hz
BASS = 260
CONTEXT = 8  # beats compared on each side of a join
SHOWN = 10


def spectrum(sound, window, step):
    """The strength of each pitch over time."""
    count = max((len(sound) - window) // step, 0)
    shape, strengths = np.hanning(window), np.empty((count, window // 2 + 1), "f4")
    for first in range(0, count, 2000):
        rows = np.arange(first, min(count, first + 2000))
        strengths[rows] = np.abs(np.fft.rfft(sound[rows[:, None] * step + np.arange(window)] * shape))
    return strengths


def onsets(strengths, low, high):
    """How much louder the sound gets at each moment, which peaks when a note or a drum starts."""
    rises = np.maximum(np.diff(np.log1p(30 * strengths[:, low:high]), axis=0), 0).sum(1)
    rises = np.r_[0, rises]
    return np.maximum(rises - np.convolve(rises, np.ones(173) / 173, "same"), 0)


def follow(strength, bpm, stiffness):
    """The best chain of beats: on strong onsets, with gaps near the tempo. A stiffer chain drifts less."""
    gap = 60 / bpm * FRAMES_PER_SECOND
    gaps = np.arange(int(gap * .7), int(gap * 1.4))
    cost = -stiffness * np.log(gaps / gap) ** 2
    total, before = strength.copy(), np.full(len(strength), -1)
    for frame in range(gaps[-1], len(strength)):
        choices = total[frame - gaps] + cost
        best = choices.argmax()
        if choices[best] > 0:
            total[frame] = strength[frame] + choices[best]
            before[frame] = frame - gaps[best]
    last = len(strength) - int(gap) + total[-int(gap):].argmax()
    chain = [last]
    while before[chain[-1]] >= 0:
        chain.append(before[chain[-1]])
    return np.array(chain[::-1])


def smoothed_onsets(sound):
    strengths = spectrum(sound, WINDOW, STEP)
    if len(strengths) < 2 * 173:
        raise SongError("no beats found: the song is too short")
    strength = np.convolve(onsets(strengths, 2, 372), np.hanning(9) / np.hanning(9).sum(), "same")
    if not strength.std():
        raise SongError("no beats found: the song is silent")
    return strengths, strength / strength.std()


def seconds(frames):
    return frames / FRAMES_PER_SECOND + WINDOW / 2 / RATE


def track(sound, bpm):
    """The time of every beat. The tempo may drift around bpm."""
    return seconds(follow(smoothed_onsets(sound)[1], bpm, 120))


def report(sound, bpm):
    """The beats, and lines that say how far to trust them and where bars may start."""
    strengths, strength = smoothed_onsets(sound)
    frames, stiffer = follow(strength, bpm, 120), follow(strength, bpm, 300)
    times = seconds(frames)
    slow, usual, fast = (60 / gap for gap in np.percentile(np.diff(times), [95, 50, 5]))
    same = np.mean([np.abs(stiffer - frame).min() < FRAMES_PER_SECOND * .05 for frame in frames])

    def near(curve, frame):
        return curve[max(0, frame - 4):frame + 5].max()
    every, bass = onsets(strengths, 2, 372), onsets(strengths, 2, 9)
    on = np.mean([near(every, frame) for frame in frames])
    between = np.mean([near(every, (a + b) // 2) for a, b in zip(frames, frames[1:])])
    lines = [f"{len(times)} beats from {times[0]:.2f} to {times[-1]:.2f} s, {usual:.1f} BPM ({slow:.1f} to {fast:.1f})",
             f"a second, stiffer search agrees on {same:.0%} of them",
             f"sound starts {on / max(between, 1e-9):.1f} times as strongly on a beat as halfway between two"]
    notes = harmony(sound, times)
    moves = np.r_[0, 1 - (notes[1:] * notes[:-1]).sum(1)]
    thumps = np.array([near(bass, frame) for frame in frames])
    for name, strong in (("chord changes", moves), ("bass", thumps)):
        for count in (3, 4):
            parts = np.array([strong[first::count].mean() for first in range(count)])
            shares = " ".join(f"{part:.0%}" for part in parts / max(parts.sum(), 1e-9))
            lines.append(f"{name}, in groups of {count}: {shares}")
    return times, lines


def harmony(sound, times):
    """For each beat, how strong each of the 12 notes is, overall and in the bass."""
    step, window = 512, 4096
    strengths = spectrum(sound, window, step)
    pitches = np.fft.rfftfreq(window, 1 / RATE)
    overall, bass = np.zeros((len(strengths), 12)), np.zeros((len(strengths), 12))
    for index, pitch in enumerate(pitches):
        if LOW <= pitch <= HIGH:
            note = round(69 + 12 * np.log2(pitch / 440)) % 12
            overall[:, note] += strengths[:, index]
            if pitch < BASS:
                bass[:, note] += strengths[:, index]
    middles = (np.arange(len(strengths)) * step + window / 2) / RATE
    rows = []
    for start, end in zip(times, times[1:]):
        during = (middles >= start) & (middles < end)
        if not during.any():
            during = np.abs(middles - (start + end) / 2).argmin()[None]
        parts = overall[during].mean(0), bass[during].mean(0)
        rows.append(np.concatenate([part / (np.linalg.norm(part) + 1e-9) for part in parts]) / np.sqrt(2))
    return np.array(rows)


@dataclass
class Join:
    score: float  # 1 is identical harmony and level
    leave: int  # beat numbers
    to: int
    removed: float  # seconds


def joins(sound, times, shortest, longest):
    """Pairs of beats where the music around them matches, so the part between can be left out. Best first."""
    notes = harmony(sound, times)
    alike = notes @ notes.T
    loud = np.array([20 * np.log10(np.sqrt((sound[int(a * RATE):int(b * RATE)] ** 2).mean()) + 1e-9)
                     for a, b in zip(times, times[1:])])
    found = []
    for leave in range(CONTEXT, len(notes) - CONTEXT):
        for to in range(leave + 1, len(notes) - CONTEXT):
            removed = times[to] - times[leave]
            if shortest <= removed <= longest:
                score = np.mean([alike[leave + near, to + near] for near in range(-CONTEXT, CONTEXT)])
                score -= .004 * abs(loud[leave - 4:leave].mean() - loud[to:to + 4].mean())
                found.append(Join(float(score), leave, to, float(removed)))
    best = []
    for join in sorted(found, key=lambda join: -join.score):
        if not any(abs(join.leave - other.leave) < 4 and abs(join.to - other.to) < 4 for other in best):
            best.append(join)
        if len(best) == SHOWN:
            break
    return best
