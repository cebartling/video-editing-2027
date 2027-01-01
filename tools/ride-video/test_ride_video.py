import contextlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PIL import Image

import layouts
import ride_video
from check import check_video
from ride_video import VideoError


def frames_in(video):
    probe = ["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries",
             "stream=nb_read_packets", "-of", "csv=p=0", str(video)]
    return int(subprocess.run(probe, capture_output=True, text=True, check=True).stdout.strip(",\n"))


def frame_times(video):
    probe = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=pts_time", "-of", "csv=p=0",
             str(video)]
    shown = subprocess.run(probe, capture_output=True, text=True, check=True).stdout.split()
    return [float(time.strip(",")) for time in shown]


def picture(video, frame=0, size=(1080, 1920)):
    """One frame of a video, as a picture."""
    grab = ["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"select=eq(n\\,{frame}),scale=in_color_matrix=bt709",
            "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(grab, capture_output=True, check=True).stdout
    return Image.frombytes("RGB", size, raw)


def streams_in(video):
    probe = ["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height", "-of", "csv=p=0", str(video)]
    return subprocess.run(probe, capture_output=True, text=True, check=True).stdout.split()


def main_color(pixel):
    return "red green blue".split()[pixel.index(max(pixel))]


def white_in(image, box):
    return sum(min(pixel) > 200 for pixel in image.crop(box).get_flattened_data())


class PartsTest(unittest.TestCase):
    def parts(self, befores):
        return [(part.start, part.stop) for part in ride_video.parts([SimpleNamespace(before=b) for b in befores], 2)]

    def test_a_part_starts_at_a_plain_cut(self):
        self.assertEqual(self.parts([0, 0, 0, 0, 0, 0]), [(0, 2), (2, 4), (4, 6)])
        self.assertEqual(self.parts([0, 6, 6, 0, 0, 6]), [(0, 3), (3, 6)])

    def test_the_last_part_is_not_shorter_than_the_others(self):
        self.assertEqual(self.parts([0, 0, 0, 0, 0]), [(0, 2), (2, 5)])

    def test_dissolves_are_never_split(self):
        self.assertEqual(self.parts([0, 6, 6, 6, 6]), [(0, 5)])


class CutsTest(unittest.TestCase):
    BEATS = [0, 1, 2, 3, 4]

    def test_shots_end_on_the_beat(self):
        self.assertEqual(ride_video.cuts([{"beats": 1}, {"beats": 2}, {"beats": 1}], self.BEATS, 9), [0, 24, 72, 96])

    def test_seconds_carry_on_from_the_last_beat(self):
        self.assertEqual(ride_video.cuts([{"beats": 1}, {"seconds": 1.5}, {"seconds": 1}], self.BEATS, 9),
                         [0, 24, 60, 84])

    def test_the_last_shot_can_run_to_the_end_of_the_song(self):
        self.assertEqual(ride_video.cuts([{"beats": 1}, {}], self.BEATS, 9), [0, 24, 216])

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
                ride_video.cuts(shots, self.BEATS, 9)


class CenterTest(unittest.TestCase):
    def test_moves_steadily_between_points_and_waits_outside_them(self):
        path = [[1, .2], [3, .6]]

        self.assertEqual([round(ride_video.center_at(path, second), 3) for second in (0, 1, 2, 3, 9)],
                         [.2, .2, .4, .6, .6])
        self.assertEqual(ride_video.center_at(.3, 5), .3)


class SourcesTest(unittest.TestCase):
    """Small clips, photos and songs, and settings that use them."""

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
        subprocess.run([*make, "color=green:s=1920x1080:r=24000/1001:d=1.5", str(cls.sources / "map-1920.mp4")],
                       check=True)
        subprocess.run([*make, "color=red:s=320x180:r=24000/1001:d=2", str(cls.sources / "still.mp4")], check=True)
        subprocess.run([*make, "testsrc=s=320x180:r=24000/1001:d=2", "-pix_fmt", "yuv420p",
                        str(cls.sources / "busy.mp4")], check=True)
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

    def wide(self, *shots, **changes):
        return self.settings(*shots, layout="wide", **changes)

    def wide_then_more(self, shot):
        """The shot for two seconds, then another, so that the end does not fade the first."""
        rest = {"kind": "photo", "source": "photo.jpg", "seconds": 1.9}
        return self.wide(shot | {"seconds": 2}, rest, music={"file": str(self.sources / "long.wav"), "beats": []})

    def wide_picture(self, frame=0):
        return picture(self.out, frame, (1920, 1080))

    def segments(self):
        return sorted((self.root / "vertical-segments").glob("*.mov"))


class VideoTest(SourcesTest):
    def test_joins_every_kind_of_shot_at_the_planned_length_with_the_song(self):
        settings = self.settings(
            {"seconds": .5, "caption": "Words"}, {"seconds": .5, "kind": "drone", "source": "drone.mp4"},
            {"seconds": .5, "kind": "photo", "source": "photo.jpg"},
            {"seconds": .5, "kind": "map", "source": "map.mp4"},
            {"seconds": .5, "kind": "card", "source": "photo.jpg", "backdrop": str(self.sources / "photo.jpg")})

        self.assertEqual(ride_video.make_video(settings, self.out), 60)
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
                ride_video.make_video(self.settings({"kind": kind, "source": name, "center": center}), self.out)
                pixel = picture(self.out).getpixel((540, 960))
                self.assertEqual(pixel.index(max(pixel)), color, pixel)

    def test_the_crop_can_follow_someone(self):
        ride_video.make_video(self.settings({"center": [[0, 0], [.8, 1]]}), self.out)

        for frame, color in ((0, 0), (18, 2)):
            pixel = picture(self.out, frame).getpixel((540, 200))
            self.assertEqual(pixel.index(max(pixel)), color, pixel)

    def test_a_map_as_long_as_its_shot_holds_its_last_picture_through_the_dissolves(self):
        shots = {}, {"kind": "map", "source": "map.mp4", "seconds": 1.4}, {}

        self.assertEqual(ride_video.make_video(self.settings(*shots, music={
            "file": str(self.sources / "long.wav"), "beats": []}), self.out), 82)

    def test_beats_can_come_from_the_file_that_song_edit_writes(self):
        (self.root / "mix.json").write_text(json.dumps({"beats": [0, .5, 1, 1.5]}))
        song = {"file": str(self.sources / "song.wav"), "beats": "mix.json"}
        settings = self.settings({}, {}, music=song)
        settings.write_text(settings.read_text().replace('"seconds": 1', '"beats": 1'))

        self.assertEqual(ride_video.make_video(settings, self.out), 24)
        settings.write_text(settings.read_text().replace("mix.json", "gone.json"))
        with self.assertRaisesRegex(VideoError, "music: gone.json not found"):
            ride_video.make_video(settings, self.out)

    def test_only_the_changed_shot_is_made_again(self):
        first, second = {}, {"caption": "One"}
        ride_video.make_video(self.settings(first, second), self.out)
        before = {path: path.stat().st_mtime_ns for path in self.segments()}
        ride_video.make_video(self.settings(first, second | {"caption": "Two"}), self.out)

        kept = [path for path in self.segments() if before.get(path) == path.stat().st_mtime_ns]
        self.assertEqual((len(before), len(kept), len(self.segments())), (2, 1, 2))

    def test_shots_are_kept_when_run_from_another_folder(self):
        settings = self.settings({})
        shutil.copy(self.sources / "ride.mp4", self.root)
        settings.write_text(settings.read_text().replace(str(self.sources / "ride.mp4"), "ride.mp4"))
        ride_video.make_video(settings, self.out)
        before = [path.stat().st_mtime_ns for path in self.segments()]
        with contextlib.chdir(self.root):
            ride_video.make_video(settings.name, self.out)

        self.assertEqual([path.stat().st_mtime_ns for path in self.segments()], before)

    def test_the_title_is_on_the_first_shot_only(self):
        title = [{"text": "A RIDE", "size": 190, "top": 250}, {"text": "May 1", "size": 60, "top": 430,
                                                               "color": "yellow", "font": "label"}]
        ride_video.make_video(self.settings({"center": .1}, {"center": .1}, title=title), self.out)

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
            ({"level": .3}, "shot s0: unknown setting: level"),
        ):
            with self.subTest(message), self.assertRaisesRegex(VideoError, message):
                ride_video.make_video(self.settings(change), self.out)
            self.assertFalse(self.out.exists())

    def test_two_shots_cannot_share_an_id(self):
        with self.assertRaisesRegex(VideoError, "two shots are called a"):
            ride_video.make_video(self.settings({"id": "a"}, {"id": "a"}), self.out)

    def test_the_cover_has_its_photo_and_words(self):
        cover = {"source": str(self.sources / "photo.jpg"), "center": .1}
        settings = self.settings({}, title=[{"text": "A RIDE", "size": 190, "top": 250}], cover=cover)
        ride_video.make_cover(settings, self.root / "cover.jpg")

        with Image.open(self.root / "cover.jpg") as image:
            self.assertEqual(image.size, (1080, 1920))
            self.assertGreater(image.getpixel((540, 1500))[0], 200)
            self.assertGreater(max(min(pixel) for pixel in image.crop((200, 250, 880, 420)).get_flattened_data()), 240)

    def test_the_sheet_shows_every_shot_three_times(self):
        ride_video.make_sheet(self.settings({"caption": "Hi"}, {"kind": "photo", "source": "photo.jpg"}),
                            self.root / "sheet.jpg")

        with Image.open(self.root / "sheet.jpg") as image:
            self.assertEqual(image.size, (6 * 225, 400))
        self.assertEqual(self.segments(), [])

    def test_the_sheet_holds_the_last_picture_of_a_map_as_long_as_its_shot(self):
        ride_video.make_sheet(self.settings({"seconds": .5}, {"kind": "map", "source": "map.mp4", "seconds": 1.4},
                                            {"seconds": .5}),
                              self.root / "sheet.jpg")

        with Image.open(self.root / "sheet.jpg") as image:
            red, green, blue = image.getpixel((5 * 225 + 112, 200))
        self.assertGreater(green, max(red, blue) + 50)


class WideTest(SourcesTest):
    def test_a_title_has_the_same_shadow_as_a_caption(self):
        wide = layouts.Wide()
        title = wide.title([{"text": "Hi", "size": 76, "top": 60, "left": 70}])

        self.assertEqual(title.tobytes(), wide.caption("gopro", "Hi").tobytes())

    def test_joins_every_kind_of_shot_with_the_song(self):
        settings = self.wide(
            {"seconds": .5, "caption": "Words"}, {"seconds": .5, "kind": "drone", "source": "drone.mp4"},
            {"seconds": .5, "kind": "photo", "source": "photo.jpg"},
            {"seconds": .5, "kind": "map", "source": "map-{width}.mp4"},
            {"seconds": .5, "kind": "card", "source": "photo.jpg", "backdrop": str(self.sources / "photo.jpg")})

        self.assertEqual(ride_video.make_video(settings, self.out), 60)
        self.assertEqual(frames_in(self.out), 60)
        self.assertEqual(streams_in(self.out), ["hevc,1920,1080", "aac"])

    def test_a_4k_video_keeps_its_shots_apart_from_the_preview(self):
        settings = self.wide({"seconds": .5})
        ride_video.make_video(settings, self.out)
        ride_video.make_video(settings, self.out, 3840)

        self.assertEqual(streams_in(self.out), ["hevc,3840,2160", "aac"])
        self.assertEqual(len(self.segments()), 1)
        self.assertEqual(len(list((self.root / "vertical-segments-3840").glob("*.mov"))), 1)

    def test_shows_the_whole_width_unless_told_to_show_less(self):
        less = {"show": .4, "center": .2, "middle": .5}
        for change, right in (({}, "blue"), (less, "red")):
            for kind, source in (("gopro", "ride.mp4"), ("photo", "photo.jpg")):
                with self.subTest(kind, **change):
                    ride_video.make_video(self.wide({"kind": kind, "source": source} | change), self.out)
                    self.assertEqual(main_color(self.wide_picture(20).getpixel((1800, 540))), right)

    def test_middle_moves_the_crop_down(self):
        tall = Image.new("RGB", (640, 720), "red")
        tall.paste("blue", (0, 360, 640, 720))
        tall.save(self.root / "tall.jpg")
        for middle, color in ((0, "red"), (1, "blue")):
            photo = {"kind": "photo", "source": str(self.root / "tall.jpg"), "middle": middle}
            ride_video.make_video(self.wide(photo), self.out)
            self.assertEqual(main_color(self.wide_picture(20).getpixel((960, 540))), color)

    def test_fades_in_from_black(self):
        ride_video.make_video(self.wide({}), self.out)

        self.assertLess(max(self.wide_picture(0).getpixel((200, 540))), 20)

    def test_can_cut_straight_to_a_shot(self):
        green = {"kind": "map", "source": "map-1920.mp4", "dissolve": False}
        self.assertEqual(ride_video.make_video(self.wide({}, green, {}, music={
            "file": str(self.sources / "long.wav"), "beats": []}), self.out), 72)

        self.assertEqual(frames_in(self.out), 72)
        before, after = (self.wide_picture(frame).getpixel((200, 540)) for frame in (23, 24))
        self.assertEqual((main_color(before), main_color(after)), ("red", "green"))
        self.assertGreater(before[0], 200)
        self.assertLess(after[0], 20)

    def test_joins_many_shots_a_few_at_a_time(self):
        green = {"kind": "map", "source": "map-1920.mp4", "dissolve": False}
        settings = self.wide({}, {}, green, green, music={"file": str(self.sources / "long.wav"), "beats": []})
        with mock.patch.object(ride_video, "SHOTS_AT_ONCE", 2):
            self.assertEqual(ride_video.make_video(settings, self.out), 96)

        self.assertEqual(streams_in(self.out), ["hevc,1920,1080", "aac"])
        times = frame_times(self.out)
        self.assertEqual(len(times), 96)
        for number, time in enumerate(times):
            self.assertAlmostEqual(time, number * 1001 / 24000, delta=.001)
        before, after, last = (self.wide_picture(frame).getpixel((200, 540)) for frame in (47, 48, 95))
        self.assertEqual((main_color(before), main_color(after)), ("red", "green"))
        self.assertGreater(before[0], 200)
        self.assertLess(max(last), 30)
        self.assertEqual({path.name for path in self.root.iterdir()},
                         {"vertical.json", "vertical-segments", "out.mp4"})

    def test_any_shot_can_have_a_title_with_a_line_under_it(self):
        title = [{"text": "A RIDE", "size": 110, "top": 860, "left": 90},
                 {"text": "May 1", "size": 42, "top": 985, "left": 90, "font": "label"}]
        photo = {"kind": "photo", "source": "photo.jpg", "title": title, "seconds": 2}
        ride_video.make_video(self.wide({}, photo, photo | {"title": None, "seconds": .9}, music={
            "file": str(self.sources / "long.wav"), "beats": []}), self.out)

        orange = [self.wide_picture(frame).getpixel((120, 970)) for frame in (12, 42)]
        self.assertLess(orange[0][1], 40)
        self.assertGreater(orange[1][1], 70)
        self.assertEqual(white_in(self.wide_picture(12), (90, 860, 700, 960)), 0)
        self.assertGreater(white_in(self.wide_picture(42), (90, 860, 700, 960)), 500)

    def test_a_card_has_its_caption_beside_it(self):
        Image.new("RGB", (300, 400), "green").save(self.root / "card.jpg")
        card = {"kind": "card", "source": str(self.root / "card.jpg"), "caption": "Two\nlines",
                "backdrop": str(self.sources / "photo.jpg"), "blur": True}
        ride_video.make_video(self.wide_then_more(card), self.out)

        image = self.wide_picture(33)
        self.assertEqual(main_color(image.getpixel((1330, 540))), "green")
        self.assertGreater(white_in(image, (110, 420, 700, 660)), 500)
        self.assertLess(image.getpixel((40, 100))[0], 130)  # the backdrop is darker

    def test_a_shaded_caption_darkens_the_top(self):
        Image.new("RGB", (640, 360), "white").save(self.root / "sky.jpg")
        photo = {"kind": "photo", "source": str(self.root / "sky.jpg"), "caption": "Hi", "style": "shaded"}
        ride_video.make_video(self.wide_then_more(photo), self.out)

        image = self.wide_picture(26)
        self.assertLess(image.getpixel((1500, 20))[0], 150)
        self.assertGreater(image.getpixel((1500, 700))[0], 240)

    def test_says_what_is_wrong(self):
        for change, message in (
            ({"kind": "map", "source": "map.mp4"}, "shot s0: map.mp4 is 1080x1920, not 1920x1080"),
            ({"kind": "map", "source": "gone-{width}.mp4"}, "shot s0: .*gone-1920.mp4 not found"),
            ({"style": "quote", "caption": "Hi"}, "shot s0: quote is not a caption style; use plain, shaded"),
            ({"caption": "x" * 80}, "shot s0: .* is wider than the picture"),
            ({"show": 0}, "shot s0: show must be more than 0 and at most 1"),
        ):
            with self.subTest(message), self.assertRaisesRegex(VideoError, message):
                ride_video.make_video(self.wide(change), self.out)
        with self.assertRaisesRegex(VideoError, "round is not a layout; use tall or wide"):
            ride_video.make_video(self.settings({}, layout="round"), self.out)
        with self.assertRaisesRegex(VideoError, "a wide video is 1920 or 3840 wide, not 1000"):
            ride_video.make_video(self.wide({}), self.out, 1000)


class CheckTest(SourcesTest):
    def test_a_good_video_has_no_problems(self):
        settings = self.wide({"source": "busy.mp4", "start": 0})
        ride_video.make_video(settings, self.out)

        self.assertEqual(check_video(settings, self.out, self.out), [])

    def test_finds_a_clip_that_stands_still_but_not_a_map(self):
        clip = {"source": "still.mp4", "start": 0, "seconds": 1.7}
        still_map = {"kind": "map", "source": "map-1920.mp4", "seconds": 1.4}
        settings = self.wide(clip, still_map, music={"file": str(self.sources / "long.wav"), "beats": []})
        ride_video.make_video(settings, self.out)

        problems = check_video(settings, self.out)
        self.assertEqual(len(problems), 1, problems)
        self.assertRegex(problems[0], "shot s0 stands still at 0.8 seconds")

    def test_finds_black_in_the_middle_and_a_wrong_length(self):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=320x180:r=24000/1001:d=2",
                        str(self.root / "black.mp4")], check=True)
        settings = self.wide({"source": "busy.mp4", "start": 0, "seconds": .8},
                             {"source": str(self.root / "black.mp4"), "start": .3, "seconds": .9},
                             {"kind": "photo", "source": "photo.jpg", "seconds": 1.9},
                             music={"file": str(self.sources / "long.wav"), "beats": []})
        ride_video.make_video(settings, self.out)
        self.assertRegex(" ".join(check_video(settings, self.out)), "black at 1.0 seconds")

        shorter = self.wide({"source": "busy.mp4", "start": 0})
        self.assertIn("the video has 86 frames, not 24", check_video(shorter, self.out))

    def test_finds_a_final_that_differs_from_the_preview(self):
        settings = self.wide({"source": "busy.mp4", "start": 0})
        ride_video.make_video(settings, self.out)
        other = self.wide({"source": "still.mp4"}, music={"file": str(self.sources / "long.wav"), "beats": []})
        ride_video.make_video(other, self.root / "other.mp4")

        problems = " ".join(check_video(settings, self.out, self.root / "other.mp4"))
        self.assertRegex(problems, "looks different from the preview at")


if __name__ == "__main__":
    unittest.main()
