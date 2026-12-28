import contextlib
import io
import json
import subprocess

import numpy as np

import follow
from ride_video import VideoError, center_at
from test_ride_video import SourcesTest


def frame(*squares):
    """A gray picture with red squares, given by their middles."""
    picture = np.full((540, 960, 3), 120, "u1")
    for x, y in squares:
        picture[y - 10:y + 10, x - 10:x + 10] = (210, 30, 40)
    return picture


class FollowTest(SourcesTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for name, rate, x in (("rider", "24000/1001", "200+n*8"), ("slow", "30000/1001", "200+n*8"),
                              ("gone", "24000/1001", "if(lt(n,6),200,2000)")):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=gray:s=960x540:r={rate}:d=2",
                            "-f", "lavfi", "-i", f"color=red:s=40x40:r={rate}:d=2", "-filter_complex",
                            f"[0][1]overlay=x='{x}':y=100", "-pix_fmt", "yuv420p", str(cls.sources / f"{name}.mp4")],
                           check=True)

    def test_finds_the_middle_of_the_helmet(self):
        self.assertAlmostEqual(follow.find(frame((300, 200)), None), 300, delta=1)

    def test_finds_nothing_without_enough_red(self):
        self.assertIsNone(follow.find(frame(), None))

    def test_ignores_red_low_in_the_picture(self):
        self.assertIsNone(follow.find(frame((300, 480)), None))

    def test_stays_with_the_same_rider(self):
        self.assertAlmostEqual(follow.find(frame((300, 200), (700, 200), (712, 212)), 310), 300, delta=1)

    def test_smooths_over_frames_where_the_helmet_is_hidden(self):
        found = [.2 + .01 * n if n % 5 else None for n in range(40)]
        curve, miss = follow.smooth(found)

        np.testing.assert_allclose(curve, [.2 + .01 * n for n in range(40)], atol=1e-6)
        self.assertLess(miss, 1e-6)

    def test_the_center_follows_the_rider_through_the_shot(self):
        settings = self.settings({"seconds": .5}, {"source": "rider.mp4"}, {"seconds": .5})
        center, found, miss = follow.follow(settings, "s1")

        # The clip starts half a second in, which is 12 frames, and the square is 40 wide.
        for second in (0, .3, .9):
            place = (200 + 8 * (second + .5) * 24000 / 1001 + 20) / 960
            self.assertAlmostEqual(center_at(center, second), place, delta=.01)
        self.assertEqual((found, center[0][0]), (1, 0))
        self.assertLess(miss, .01)

    def test_uses_every_frame_of_a_drone_clip_once(self):
        settings = self.settings({"kind": "drone", "source": "slow.mp4"}, {})
        center, _, _ = follow.follow(settings, "s0")

        self.assertAlmostEqual(center_at(center, .8), (200 + 8 * (15 + .8 * 24000 / 1001) + 20) / 960, delta=.01)

    def test_says_when_it_cannot_follow(self):
        settings = self.settings({"source": "gone.mp4", "start": 0}, {"kind": "photo", "source": "photo.jpg"})
        for shot, message in (("s0", "shot s0: found a red helmet in only [0-9]+% of the frames"),
                              ("s1", "shot s1: only clips can be followed"), ("s9", "there is no shot called s9")):
            with self.subTest(shot), self.assertRaisesRegex(VideoError, message):
                follow.follow(settings, shot)

    def test_prints_a_setting_that_can_be_pasted(self):
        settings, out = self.settings({"source": "rider.mp4"}, {}), io.StringIO()
        before = settings.read_text()
        with contextlib.redirect_stdout(out):
            follow.main([str(settings), "s0"])

        self.assertGreater(len(json.loads("{" + out.getvalue().splitlines()[0].rstrip(",") + "}")["center"]), 3)
        self.assertEqual(settings.read_text(), before)
