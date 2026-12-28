import contextlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image

import vertical_video as vertical
from vertical_video import VideoError


def frames_in(video):
    probe = ["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries",
             "stream=nb_read_packets", "-of", "csv=p=0", str(video)]
    return int(subprocess.run(probe, capture_output=True, text=True, check=True).stdout.strip(",\n"))


def picture(video, frame=0):
    """One frame of a video, as a picture."""
    grab = ["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"select=eq(n\\,{frame}),scale=in_color_matrix=bt709",
            "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(grab, capture_output=True, check=True).stdout
    return Image.frombytes("RGB", (1080, 1920), raw)


class CutsTest(unittest.TestCase):
    BEATS = [0, 1, 2, 3, 4]

    def test_shots_end_on_the_beat(self):
        self.assertEqual(vertical.cuts([{"beats": 1}, {"beats": 2}, {"beats": 1}], self.BEATS, 9), [0, 24, 72, 96])

    def test_seconds_carry_on_from_the_last_beat(self):
        self.assertEqual(vertical.cuts([{"beats": 1}, {"seconds": 1.5}, {"seconds": 1}], self.BEATS, 9),
                         [0, 24, 60, 84])

    def test_the_last_shot_can_run_to_the_end_of_the_song(self):
        self.assertEqual(vertical.cuts([{"beats": 1}, {}], self.BEATS, 9), [0, 24, 216])

    def test_says_what_is_wrong_with_a_length(self):
        for shots, message in (
            ([{"id": "a", "beats": 5}], "shot a: the song has only 4 beats left"),
            ([{"id": "a"}, {"id": "b", "beats": 1}], "shot a: needs beats or seconds"),
            ([{"id": "a", "seconds": 1}, {"id": "b", "beats": 1}], "shot b: beats cannot follow seconds"),
            ([{"id": "a", "seconds": 1, "beats": 1}], "shot a: has both beats and seconds"),
            ([{"id": "a", "seconds": .2}], "shot a: needs at least 12 frames for its dissolves"),
            ([{"id": "a", "seconds": 12}], "shot a: ends after the song"),
        ):
            with self.subTest(message), self.assertRaisesRegex(VideoError, message):
                vertical.cuts(shots, self.BEATS, 9)


class CenterTest(unittest.TestCase):
    def test_moves_steadily_between_points_and_waits_outside_them(self):
        path = [[1, .2], [3, .6]]

        self.assertEqual([round(vertical.center_at(path, second), 3) for second in (0, 1, 2, 3, 9)],
                         [.2, .2, .4, .6, .6])
        self.assertEqual(vertical.center_at(.3, 5), .3)


class VideoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.sources = Path(folder.name)
        make = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i"]
        # Red on the left half, blue on the right.
        halves = "color=red:s=320x180:r={}:d=2,drawbox=x=160:w=160:h=180:color=blue:t=fill"
        for name, rate in (("ride", "24000/1001"), ("drone", "30000/1001")):
            subprocess.run([*make, halves.format(rate), "-pix_fmt", "yuv420p", str(cls.sources / f"{name}.mp4")],
                           check=True)
        subprocess.run([*make, "color=green:s=1080x1920:r=24000/1001:d=1.5", str(cls.sources / "map.mp4")], check=True)
        subprocess.run([*make, "sine=440:d=2.5", str(cls.sources / "song.wav")], check=True)
        subprocess.run([*make, "sine=440:d=4", str(cls.sources / "long.wav")], check=True)
        wide = Image.new("RGB", (640, 360), "red")
        wide.paste("blue", (320, 0, 640, 360))
        wide.save(cls.sources / "photo.jpg", quality=95)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.out = self.root / "out.mp4"

    def settings(self, *shots, **changes):
        shots = [{"id": f"s{number}", "kind": "gopro", "source": str(self.sources / "ride.mp4"), "start": .5,
                  "center": .5, "seconds": 1} | shot for number, shot in enumerate(shots)]
        for shot in shots:
            shot["source"] = str(self.sources / shot["source"])
        path = self.root / "vertical.json"
        path.write_text(json.dumps({"music": {"file": str(self.sources / "song.wav"), "beats": []},
                                    "shots": shots} | changes))
        return path

    def segments(self):
        return sorted((self.root / "vertical-segments").glob("*.mov"))

    def test_joins_every_kind_of_shot_at_the_planned_length_with_the_song(self):
        settings = self.settings(
            {"seconds": .5, "caption": "Words"}, {"seconds": .5, "kind": "drone", "source": "drone.mp4"},
            {"seconds": .5, "kind": "photo", "source": "photo.jpg"},
            {"seconds": .5, "kind": "map", "source": "map.mp4"},
            {"seconds": .5, "kind": "card", "source": "photo.jpg", "backdrop": str(self.sources / "photo.jpg")})

        self.assertEqual(vertical.make_video(settings, self.out), 60)
        self.assertEqual(frames_in(self.out), 60)
        probe = ["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height", "-of", "csv=p=0",
                 str(self.out)]
        streams = subprocess.run(probe, capture_output=True, text=True, check=True).stdout.split()
        self.assertEqual(streams, ["h264,1080,1920", "aac"])

    def test_crops_around_the_center(self):
        for name, center, color in (("ride.mp4", .1, 0), ("ride.mp4", .9, 2),
                                    ("photo.jpg", .1, 0), ("photo.jpg", .9, 2)):
            with self.subTest(name, center=center):
                kind = "photo" if name == "photo.jpg" else "gopro"
                vertical.make_video(self.settings({"kind": kind, "source": name, "center": center}), self.out)
                pixel = picture(self.out).getpixel((540, 960))
                self.assertEqual(pixel.index(max(pixel)), color, pixel)

    def test_the_crop_can_follow_someone(self):
        vertical.make_video(self.settings({"center": [[0, 0], [.8, 1]]}), self.out)

        for frame, color in ((0, 0), (18, 2)):
            pixel = picture(self.out, frame).getpixel((540, 200))
            self.assertEqual(pixel.index(max(pixel)), color, pixel)

    def test_a_map_as_long_as_its_shot_holds_its_last_picture_through_the_dissolves(self):
        shots = {}, {"kind": "map", "source": "map.mp4", "seconds": 1.4}, {}

        self.assertEqual(vertical.make_video(self.settings(*shots, music={
            "file": str(self.sources / "long.wav"), "beats": []}), self.out), 82)

    def test_beats_can_come_from_the_file_that_song_edit_writes(self):
        (self.root / "mix.json").write_text(json.dumps({"beats": [0, .5, 1, 1.5]}))
        song = {"file": str(self.sources / "song.wav"), "beats": "mix.json"}
        settings = self.settings({}, {}, music=song)
        settings.write_text(settings.read_text().replace('"seconds": 1', '"beats": 1'))

        self.assertEqual(vertical.make_video(settings, self.out), 24)
        settings.write_text(settings.read_text().replace("mix.json", "gone.json"))
        with self.assertRaisesRegex(VideoError, "music: gone.json not found"):
            vertical.make_video(settings, self.out)

    def test_only_the_changed_shot_is_made_again(self):
        first, second = {}, {"caption": "One"}
        vertical.make_video(self.settings(first, second), self.out)
        before = {path: path.stat().st_mtime_ns for path in self.segments()}
        vertical.make_video(self.settings(first, second | {"caption": "Two"}), self.out)

        kept = [path for path in self.segments() if before.get(path) == path.stat().st_mtime_ns]
        self.assertEqual((len(before), len(kept), len(self.segments())), (2, 1, 2))

    def test_shots_are_kept_when_run_from_another_folder(self):
        settings = self.settings({})
        shutil.copy(self.sources / "ride.mp4", self.root)
        settings.write_text(settings.read_text().replace(str(self.sources / "ride.mp4"), "ride.mp4"))
        vertical.make_video(settings, self.out)
        before = [path.stat().st_mtime_ns for path in self.segments()]
        with contextlib.chdir(self.root):
            vertical.make_video(settings.name, self.out)

        self.assertEqual([path.stat().st_mtime_ns for path in self.segments()], before)

    def test_the_title_is_on_the_first_shot_only(self):
        title = [{"text": "A RIDE", "size": 190, "top": 250}, {"text": "May 1", "size": 60, "top": 430,
                                                               "color": "yellow", "font": "label"}]
        vertical.make_video(self.settings({"center": .1}, {"center": .1}, title=title), self.out)

        def white(frame):
            area = picture(self.out, frame).crop((200, 250, 880, 420))
            return sum(min(pixel) > 200 for pixel in area.get_flattened_data())
        self.assertGreater(white(12), 1000)
        self.assertEqual(white(40), 0)

    def test_says_what_is_wrong(self):
        for change, message in (
            ({"source": "gone.mp4"}, "shot s0: .*gone.mp4 not found"),
            ({"start": 1.8}, "shot s0: ride.mp4 is too short .* of 24 frames"),
            ({"kind": "map", "source": "map.mp4", "seconds": 2.4}, "shot s0: map.mp4 is too short .*lasts 2.4 seconds"),
            ({"kind": "map"}, "shot s0: ride.mp4 is 320x180, not 1080x1920"),
            ({"kind": "movie"}, "shot s0: movie is not a kind of shot"),
            ({"kind": "card", "source": "photo.jpg"}, "shot s0: a card needs a backdrop"),
            ({"caption": "x" * 80}, "shot s0: .* is wider than the picture"),
            ({"style": "loud", "caption": "Hi"}, "shot s0: loud is not a caption style"),
            ({"middle": .3}, "shot s0: unknown setting: middle"),
        ):
            with self.subTest(message), self.assertRaisesRegex(VideoError, message):
                vertical.make_video(self.settings(change), self.out)
            self.assertFalse(self.out.exists())

    def test_two_shots_cannot_share_an_id(self):
        with self.assertRaisesRegex(VideoError, "two shots are called a"):
            vertical.make_video(self.settings({"id": "a"}, {"id": "a"}), self.out)

    def test_the_cover_has_its_photo_and_words(self):
        cover = {"source": str(self.sources / "photo.jpg"), "center": .1}
        settings = self.settings({}, title=[{"text": "A RIDE", "size": 190, "top": 250}], cover=cover)
        vertical.make_cover(settings, self.root / "cover.jpg")

        with Image.open(self.root / "cover.jpg") as image:
            self.assertEqual(image.size, (1080, 1920))
            self.assertGreater(image.getpixel((540, 1500))[0], 200)
            self.assertGreater(max(min(pixel) for pixel in image.crop((200, 250, 880, 420)).get_flattened_data()), 240)

    def test_the_sheet_shows_every_shot_three_times(self):
        vertical.make_sheet(self.settings({"caption": "Hi"}, {"kind": "photo", "source": "photo.jpg"}),
                            self.root / "sheet.jpg")

        with Image.open(self.root / "sheet.jpg") as image:
            self.assertEqual(image.size, (6 * vertical.SHEET[0], vertical.SHEET[1]))
        self.assertEqual(self.segments(), [])


if __name__ == "__main__":
    unittest.main()
