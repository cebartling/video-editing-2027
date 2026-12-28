import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import prepare


class PrepareTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.clip = self.folder / "GX010001.MP4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=2560x1440:r=24000/1001:d=2",
                        "-f", "lavfi", "-i", "sine=d=2", "-shortest", "-pix_fmt", "yuv420p", self.clip], check=True)
        self.out = self.folder / "footage"

    def test_copies_are_small_and_keep_every_frame(self):
        prepare.main([str(self.out), str(self.clip), "--title", "Ride"])

        footage = json.loads((self.out / "footage.json").read_text())
        copy = self.out / "media/GX010001.mp4"
        self.assertEqual(footage, {"title": "Ride", "recordings": [
            {"id": "GX010001", "media": "media/GX010001.mp4", "frames": prepare.probe(self.clip)["frames"],
             "frame_duration": 1001, "timescale": 24000}]})
        self.assertEqual(prepare.probe(copy)["height"], 1080)
        self.assertEqual(prepare.probe(copy)["frames"], prepare.probe(self.clip)["frames"])

    def test_running_again_keeps_the_marks_and_the_copies(self):
        prepare.main([str(self.out), str(self.clip)])
        copy = self.out / "media/GX010001.mp4"
        made = copy.stat().st_mtime_ns
        (self.out / "marks.json").write_text("{}")
        prepare.main([str(self.out), str(self.clip)])

        self.assertEqual(copy.stat().st_mtime_ns, made)
        self.assertEqual((self.out / "marks.json").read_text(), "{}")

    def test_two_recordings_with_one_name_are_an_error(self):
        with self.assertRaisesRegex(SystemExit, "GX010001"):
            prepare.main([str(self.out), str(self.clip), str(self.clip)])

    def test_a_missing_recording_is_an_error(self):
        with self.assertRaisesRegex(SystemExit, "nothing.MP4"):
            prepare.main([str(self.out), str(self.folder / "nothing.MP4")])


if __name__ == "__main__":
    unittest.main()
