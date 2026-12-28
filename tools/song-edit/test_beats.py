import unittest

import numpy as np

import beats
from audio import SongError

RATE = beats.RATE


def clicks(times, seconds):
    """A short burst of noise at each time."""
    sound = np.zeros(int(seconds * RATE), "f4")
    burst = np.random.default_rng(1).normal(0, .5, 400) * np.linspace(1, 0, 400)
    for time in times:
        start = int(time * RATE)
        sound[start:start + 400] += burst[:len(sound) - start]
    return sound


def chords(notes, beat_seconds):
    """One note for each beat, each starting with a click."""
    clock = np.arange(int(beat_seconds * RATE)) / RATE
    sound = np.concatenate([.2 * np.sin(2 * np.pi * 220 * 2 ** (note / 12) * clock) for note in notes])
    times = np.arange(len(notes)) * beat_seconds
    return (sound + clicks(times, len(sound) / RATE + 1)[:len(sound)]).astype("f4"), times


class TrackTest(unittest.TestCase):
    def test_follows_a_tempo_that_drifts(self):
        gaps = 60 / np.linspace(94, 106, 60)
        true = .5 + np.r_[0, np.cumsum(gaps)]
        found = beats.track(clicks(true, true[-1] + .3), 100)

        nearest = [np.abs(true - time).min() for time in found]
        self.assertLess(max(nearest), .03)
        self.assertGreaterEqual(len(found), len(true) - 2)

    def test_says_when_there_is_nothing_to_follow(self):
        for sound in (np.zeros(RATE * 5, "f4"), np.zeros(200, "f4")):
            with self.assertRaisesRegex(SongError, "no beats"):
                beats.track(sound, 100)


class JoinsTest(unittest.TestCase):
    def test_finds_the_place_where_the_song_repeats(self):
        verse = [0, 4, 7, 11, 2, 9, 5, 1, 8, 3, 10, 6, 0, 7, 2, 5]
        sound, times = chords(verse * 4, .5)
        found = beats.joins(sound, times, 7, 9)

        self.assertEqual(found[0].to - found[0].leave, 16)
        self.assertAlmostEqual(found[0].removed, 8, 2)
        self.assertGreater(found[0].score, .95)
        self.assertTrue(all(7 <= join.removed <= 9 for join in found))
        self.assertEqual([join.score for join in found], sorted((join.score for join in found), reverse=True))


if __name__ == "__main__":
    unittest.main()
