import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import storyboard_prep as prep
from test_rough_map import write_gpx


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

    def plan_of_three(self, **changes):
        """Three shots from ride.mp4, starting at 0, 0.5 and 1 seconds."""
        shots = [{
            "id": name, "part": "", "why": "", "caption": "", "frames": 12,
            "clip": {"id": "a", "title": "", "kind": "gopro", "source": "ride.mp4", "start": start},
        } for name, start in (("one", 0), ("two", 0.5), ("three", 1))]
        path = self.root / "plan.json"
        path.write_text(json.dumps({"title": "A ride", "shots": shots} | changes))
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

    def test_adds_frames_for_a_dissolve_wherever_a_shot_meets_another(self):
        prep.prepare(self.plan_of_three(), self.out)
        storyboard = self.storyboard()

        self.assertEqual(storyboard["handle"], 6)
        self.assertEqual([shot["frames"] for shot in storyboard["shots"]], [12, 12, 12])
        self.assertEqual([frames_in(self.out / shot["clip"]["media"]) for shot in storyboard["shots"]], [18, 24, 18])

    def test_the_added_frames_come_from_just_before_the_start(self):
        self.assertAlmostEqual(prep.start_with_handle(10, 6), 10 - 6 * 1001 / 24000)
        self.assertEqual(prep.start_with_handle(0.1, 6), 0)

    def test_names_a_shot_too_short_for_its_dissolves(self):
        with self.assertRaisesRegex(prep.PrepError, "climb.*at least 12 frames"):
            prep.prepare(self.plan(frames=11), self.out)

    def test_copies_the_music_into_the_folder_once(self):
        make = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=d=1", str(self.root / "song.wav")]
        subprocess.run(make, check=True)
        prep.prepare(self.plan_of_three(music="song.wav"), self.out)
        music = self.out / self.storyboard()["music"]
        made = music.stat().st_mtime_ns

        self.assertEqual(prep.prepare(self.plan_of_three(music="song.wav"), self.out), 0)
        self.assertEqual(music.stat().st_mtime_ns, made)

    def test_has_no_music_when_the_plan_has_none(self):
        prep.prepare(self.plan(), self.out)

        self.assertNotIn("music", self.storyboard())

    def test_says_when_the_music_is_missing(self):
        with self.assertRaisesRegex(prep.PrepError, "music: gone.wav not found"):
            prep.prepare(self.plan_of_three(music="gone.wav"), self.out)

    def map_clip(self, **settings):
        return {"id": "m", "title": "The way", "kind": "map", "map": {"route": ["ride.gpx"]} | settings}

    def test_draws_a_map_as_long_as_any_other_clip(self):
        write_gpx(self.root / "ride.gpx", [(38, -108), (38.1, -108.1)])
        plan = json.loads(self.plan_of_three().read_text())
        plan["shots"][1]["clip"] = self.map_clip()
        (self.root / "plan.json").write_text(json.dumps(plan))
        prep.prepare(self.root / "plan.json", self.out)
        clip = self.storyboard()["shots"][1]["clip"]

        self.assertEqual(frames_in(self.out / clip["media"]), 24)
        self.assertEqual(set(clip), {"id", "title", "kind", "media"})

    def test_draws_a_map_again_when_its_settings_or_files_change(self):
        def prepare(**settings):
            return prep.prepare(self.plan(clip=self.map_clip(**settings), alternatives=[]), self.out)

        write_gpx(self.root / "ride.gpx", [(38, -108), (38.1, -108.1)])
        self.assertEqual([prepare(), prepare(), prepare(dot=[[0, 1], [1, 2]])], [1, 0, 1])
        write_gpx(self.root / "ride.gpx", [(38, -108), (38.2, -108.1)])
        self.assertEqual(prepare(), 1)

    def test_stops_when_drawing_fails_midway(self):
        def pictures():
            yield b"0"
            raise RuntimeError("no more")

        with self.assertRaisesRegex(RuntimeError, "no more"):
            prep.run_ffmpeg("map", ["ffmpeg", "-v", "error", "-f", "s8", "-i", "-", "-f", "null", "-"], pictures())

    def test_names_the_shot_when_a_map_is_wrong(self):
        with self.assertRaisesRegex(prep.PrepError, "climb.*m: ride.gpx not found"):
            prep.prepare(self.plan(clip=self.map_clip()), self.out)

    def test_leaves_the_review_alone(self):
        self.out.mkdir()
        (self.out / "review.json").write_text("answers")
        prep.prepare(self.plan(), self.out)

        self.assertEqual((self.out / "review.json").read_text(), "answers")

    def test_names_the_shot_when_a_source_is_too_short(self):
        clip = {"id": "a", "title": "", "kind": "gopro", "source": "ride.mp4", "start": 1.5}
        with self.assertRaisesRegex(prep.PrepError, "climb.*a.*ride.mp4 from 1.5 s is too short"):
            prep.prepare(self.plan(clip=clip), self.out)
        self.assertFalse((self.out / "storyboard.json").exists())

    def test_names_the_shot_when_a_source_is_missing(self):
        clip = {"id": "a", "title": "", "kind": "gopro", "source": "gone.mp4"}
        with self.assertRaisesRegex(prep.PrepError, "climb.*gone.mp4"):
            prep.prepare(self.plan(clip=clip), self.out)


if __name__ == "__main__":
    unittest.main()
