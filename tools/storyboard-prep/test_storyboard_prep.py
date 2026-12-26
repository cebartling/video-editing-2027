import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import storyboard_prep as prep


def frames_in(video):
    probe = ["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries",
             "stream=nb_read_packets", "-of", "csv=p=0", str(video)]
    return int(subprocess.run(probe, capture_output=True, text=True, check=True).stdout.strip(",\n"))


class PrepareTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.out = self.root / "storyboard"
        make = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i"]
        subprocess.run([*make, "testsrc=s=320x180:r=30:d=2", str(self.root / "ride.mp4")], check=True)
        subprocess.run([*make, "color=red:s=90x160", "-frames:v", "1", str(self.root / "photo.jpg")], check=True)

    def plan(self, **changes):
        shot = {
            "id": "climb", "part": "The climb", "why": "Shows the effort", "caption": "", "frames": 24,
            "clip": {"id": "a", "title": "Pushing", "kind": "gopro", "source": "ride.mp4", "start": 0.5},
            "alternatives": [{"id": "b", "title": "Resting", "kind": "photo", "source": "photo.jpg"}],
        } | changes
        path = self.root / "plan.json"
        path.write_text(json.dumps({"title": "A ride", "shots": [shot]}))
        return path

    def storyboard(self):
        return json.loads((self.out / "storyboard.json").read_text())

    def media(self):
        shot = self.storyboard()["shots"][0]
        return [self.out / clip["media"] for clip in [shot["clip"], *shot["alternatives"]]]

    def test_every_choice_is_exactly_as_long_as_its_shot(self):
        prep.prepare(self.plan(), self.out)

        self.assertEqual([frames_in(video) for video in self.media()], [24, 24])

    def test_keeps_what_the_viewer_shows_and_drops_source_paths(self):
        prep.prepare(self.plan(), self.out)
        shot = self.storyboard()["shots"][0]

        self.assertEqual((shot["why"], shot["frames"]), ("Shows the effort", 24))
        self.assertEqual(set(shot["clip"]), {"id", "title", "kind", "media"})

    def test_makes_a_clip_again_only_when_its_settings_change(self):
        prep.prepare(self.plan(), self.out)
        before = [(video, video.stat().st_mtime_ns) for video in self.media()]
        self.assertEqual(prep.prepare(self.plan(), self.out), 0)
        self.assertEqual([(video, video.stat().st_mtime_ns) for video in self.media()], before)

        self.assertEqual(prep.prepare(self.plan(frames=12), self.out), 2)
        self.assertEqual([frames_in(video) for video in self.media()], [12, 12])

    def test_photos_fill_the_frame_and_cards_show_the_whole_picture(self):
        def corner(kind):
            clip = {"id": "a", "title": "", "kind": kind, "source": "photo.jpg"}
            prep.prepare(self.plan(clip=clip, alternatives=[]), self.out)
            grab = ["ffmpeg", "-v", "error", "-i", str(self.media()[0]), "-frames:v", "1", "-vf", "crop=2:2:20:20",
                    "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
            return subprocess.run(grab, capture_output=True, check=True).stdout[0]

        self.assertGreater(corner("photo"), 200)
        self.assertLess(corner("card"), 30)

    def test_leaves_the_review_alone(self):
        self.out.mkdir()
        (self.out / "review.json").write_text("answers")
        prep.prepare(self.plan(), self.out)

        self.assertEqual((self.out / "review.json").read_text(), "answers")

    def test_names_the_shot_when_a_source_is_too_short(self):
        clip = {"id": "a", "title": "", "kind": "gopro", "source": "ride.mp4", "start": 1.5}
        with self.assertRaisesRegex(prep.PrepError, "climb.*a.*too short"):
            prep.prepare(self.plan(clip=clip), self.out)
        self.assertFalse((self.out / "storyboard.json").exists())

    def test_names_the_shot_when_a_source_is_missing(self):
        clip = {"id": "a", "title": "", "kind": "gopro", "source": "gone.mp4"}
        with self.assertRaisesRegex(prep.PrepError, "climb.*gone.mp4"):
            prep.prepare(self.plan(clip=clip), self.out)


if __name__ == "__main__":
    unittest.main()
