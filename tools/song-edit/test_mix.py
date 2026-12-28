import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

import audio
import mix
from audio import RATE, SongError


def tone(pitch, seconds, loud=.2):
    clock = np.arange(int(seconds * RATE)) / RATE
    return np.repeat((loud * np.sin(2 * np.pi * pitch * clock))[:, None], 2, 1).astype("f4")


def pitch_at(sound, second):
    """The strongest pitch in the half second from here."""
    part = sound[int(second * RATE):int((second + .5) * RATE), 0]
    return np.abs(np.fft.rfft(part)).argmax() / (len(part) / RATE)


class MixTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        audio.write(self.root / "low.wav", tone(300, 12))
        audio.write(self.root / "high.wav", tone(900, 12))
        # A different pitch every 2 seconds: 200, 400, 600, ...
        audio.write(self.root / "steps.wav", np.concatenate([tone(200 * step, 2) for step in range(1, 7)]))
        (self.root / "beats.json").write_text(json.dumps({"beats": [float(beat) for beat in range(12)]}))

    def mix(self, *songs, **settings):
        path = self.root / "music.json"
        path.write_text(json.dumps({"songs": list(songs)} | settings))
        mix.make_mix(path, self.root / "mix.wav")
        self.notes = json.loads((self.root / "mix.json").read_text())
        return audio.read(self.root / "mix.wav")

    def test_the_next_song_starts_where_the_last_one_ends(self):
        sound = self.mix({"file": "low.wav", "beats": "beats.json", "end": "beat 6"},
                         {"file": "high.wav", "beats": "beats.json", "start": "beat 4", "end": "beat 8"})

        self.assertAlmostEqual(len(sound) / RATE, 10, 2)
        self.assertEqual([round(pitch_at(sound, second)) for second in (1, 5, 8, 9)], [300, 300, 900, 900])
        self.assertEqual(self.notes["beats"], [float(beat) for beat in range(10)])
        self.assertEqual([(song["from"], song["to"]) for song in self.notes["songs"]], [(0, 6), (6, 10)])

    def test_a_first_song_that_starts_on_a_beat_gets_a_moment_before_it(self):
        self.mix({"file": "low.wav", "beats": "beats.json", "start": "beat 3", "end": "beat 6"})

        self.assertEqual(self.notes["beats"], [.06, 1.06, 2.06])
        self.assertEqual(self.notes["length"], 3.06)

    def test_a_jump_leaves_out_a_section(self):
        sound = self.mix({"file": "steps.wav", "beats": "beats.json", "jumps": [["beat 4", "beat 8"]]})

        self.assertAlmostEqual(len(sound) / RATE, 8, 1)
        self.assertEqual([round(pitch_at(sound, second), -1) for second in (1, 3, 5, 7)], [200, 400, 1000, 1200])
        self.assertTrue(np.allclose(np.diff(self.notes["beats"]), 1, atol=.001))
        self.assertEqual(len(self.notes["beats"]), 8)

    def test_a_jump_back_repeats_a_section(self):
        sound = self.mix({"file": "steps.wav", "beats": "beats.json", "jumps": [["beat 4", "beat 2"]]})

        self.assertAlmostEqual(len(sound) / RATE, 14, 1)
        self.assertEqual([round(pitch_at(sound, second), -1) for second in (1, 3, 5, 7)], [200, 400, 400, 600])
        self.assertEqual(len(self.notes["beats"]), 14)

    def test_a_jump_lines_up_a_true_repeat_and_otherwise_trusts_the_beat(self):
        noise = np.random.default_rng(2).normal(0, .1, (2, 4 * RATE, 1)).repeat(2, 2)
        leave, late = 2 * RATE, 400
        repeat = np.concatenate([noise[0], noise[0]])
        self.assertEqual(mix.line_up(repeat, leave, 4 * RATE + leave + late), 4 * RATE + leave)
        different = np.concatenate([noise[0], noise[1]])
        self.assertEqual(mix.line_up(different, leave, 4 * RATE + leave + late), 4 * RATE + leave + late)

    def test_a_steady_song_needs_only_its_tempo_and_first_beat(self):
        self.mix({"file": "low.wav", "beats": {"bpm": 120, "first": .25}, "end": "beat 4"})

        self.assertEqual(self.notes["beats"], [.25, .75, 1.25, 1.75])

    def test_the_mix_has_the_loudness_asked_for_and_no_sharp_peaks(self):
        for loudness in (-15, -20):
            sound = self.mix({"file": "low.wav"}, loudness=loudness)
            self.assertAlmostEqual(audio.loudness(sound), loudness, delta=.3)
        loud = tone(300, 6, .05)
        loud[RATE:RATE + 2000] *= 18
        audio.write(self.root / "peaks.wav", loud)
        self.assertLess(np.abs(self.mix({"file": "peaks.wav"})).max(), .87)

    def test_songs_can_be_louder_or_quieter_than_each_other(self):
        sound = self.mix({"file": "low.wav", "end": 6, "tail": 0}, {"file": "high.wav", "end": 6, "loudness": -21})

        before, after = (audio.level(sound[int(a * RATE):int((a + 2) * RATE)]) for a in (2, 8))
        # Loudness is weighted by pitch, so compare it with what the ear-weighted meter says.
        first, second = (audio.loudness(sound[int(a * RATE):int((a + 4) * RATE)]) for a in (1, 7))
        self.assertAlmostEqual(first - second, 6, delta=.3)
        self.assertGreater(before, after)

    def test_levels_change_the_volume_along_the_song(self):
        sound = self.mix({"file": "low.wav", "levels": [[4, 0], [6, -12]]})

        early, late = (audio.level(sound[int(a * RATE):int((a + 1) * RATE)]) for a in (2, 8))
        self.assertAlmostEqual(early - late, 12, delta=.3)

    def test_fades(self):
        sound = self.mix({"file": "low.wav", "start": 4, "end": 10, "lead_in": 2, "fade_out": 2})

        levels = [audio.level(sound[int(a * RATE):int((a + .2) * RATE)]) for a in (0, 1, 4, 7.8)]
        self.assertAlmostEqual(len(sound) / RATE, 8, 2)
        self.assertTrue(levels[0] < levels[1] - 10 and levels[1] < levels[2] - 3 and levels[3] < levels[2] - 10, levels)

    def test_the_tail_plays_on_under_the_next_song(self):
        songs = {"file": "low.wav", "end": 5, "tail": 3}, {"file": "high.wav", "end": 6}
        part = self.mix(*songs)[int(5.2 * RATE):int(5.7 * RATE), 0]
        heard = np.abs(np.fft.rfft(part))

        self.assertGreater(heard[150], heard.max() * .2)
        self.assertGreater(heard[450], heard.max() * .2)

    def test_says_what_is_wrong(self):
        song = {"file": "low.wav", "beats": "beats.json"}
        for change, message in (
            ({"file": "gone.wav"}, "gone.wav not found"),
            ({"start": "beat 40"}, "low.wav: beat 40 is not in the song, which has 12 beats"),
            ({"start": "bar 4"}, 'low.wav: "bar 4" is not a place; use seconds or "beat 12"'),
            ({"start": "beat 2", "beats": None}, "low.wav: beat 2 needs beats"),
            ({"end": 60}, "low.wav: 60 seconds is after the song, which lasts 12.0"),
            ({"start": 8, "end": 3}, "low.wav: nothing is left between 8.00 and 3.00 seconds"),
            ({"jumps": [["beat 4", "beat 9"], ["beat 6", "beat 10"]]}, "low.wav: nothing is left"),
            ({"volume": 3}, "low.wav: unknown setting: volume"),
            ({"beats": {"bpm": 120}}, "low.wav: steady beats need bpm and first"),
        ):
            with self.subTest(message), self.assertRaisesRegex(SongError, message):
                self.mix(song | change)
        self.assertFalse((self.root / "mix.wav").exists())

    def test_says_what_is_missing_from_the_settings(self):
        path = self.root / "music.json"
        for text, message in (("{", "music.json is not valid JSON"), ("{}", "music.json: songs is missing"),
                              ('{"songs": [{"start": 3}]}', "song 1: file is missing")):
            path.write_text(text)
            with self.subTest(message), self.assertRaisesRegex(SongError, message):
                mix.make_mix(path, self.root / "mix.wav")

    def test_silence_cannot_be_made_louder(self):
        audio.write(self.root / "silence.wav", np.zeros((RATE * 3, 2), "f4"))
        with self.assertRaisesRegex(SongError, "silence.wav: too quiet"):
            self.mix({"file": "silence.wav"})


if __name__ == "__main__":
    unittest.main()
