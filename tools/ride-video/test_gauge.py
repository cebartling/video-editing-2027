import json
import tempfile
import unittest
from pathlib import Path

from gauge import GaugeError, Profile, readout
from ride_video import VideoError, make_sheet, make_video
from test_ride_video import SourcesTest

HILL = {"miles": [0, 1, 2, 3], "feet": [1000, 1200, 1200, 1100], "grades": [4, 4, 0, -2]}


class ProfileTest(unittest.TestCase):
    def test_finds_heights_and_grades_between_its_points(self):
        self.assertEqual(Profile(HILL).at(.5), (1100, 4))
        self.assertEqual(Profile(HILL).at(2.5), (1150, -1))
        self.assertEqual(Profile(HILL).at(9), (1100, -2))

    def test_explains_a_file_that_is_not_a_profile(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "profile.json"
            for text, message in (("{}", "miles"), ("no", "JSON"), (json.dumps(HILL | {"feet": [1]}), "same length")):
                path.write_text(text)
                with self.subTest(text), self.assertRaisesRegex(GaugeError, message):
                    Profile.read(path)


class ReadoutTest(unittest.TestCase):
    def test_a_grade_has_its_sign_unless_it_is_level(self):
        self.assertEqual([readout(grade) for grade in (2.64, -1.8, .04, -.04)], ["+2.6%", "\u22121.8%", "0.0%", "0.0%"])


class GaugeVideoTest(SourcesTest):
    def setUp(self):
        super().setUp()
        (self.root / "profile.json").write_text(json.dumps(HILL))

    def shown(self, kind, miles=(.5, .6)):
        """The middle of a clip between two photos, away from the fades of the video."""
        photo = {"kind": "photo", "source": "photo.jpg"}
        clip = {"source": "still.mp4", "start": .5, "seconds": 1, "miles": miles, "gauge": kind}
        make_video(self.wide(photo | {"seconds": .7}, clip, photo | {"seconds": .8}), self.out)
        return self.wide_picture(23)  # after the dissolve, and before the end fades out

    def wide(self, *shots, **changes):
        return super().wide(*shots, profile="profile.json", **changes)

    def test_the_grade_is_in_the_lower_left_corner_and_the_rest_is_clear(self):
        image = self.shown("grade")

        self.assertGreater(brightest(image.crop((60, 900, 400, 1040))), 240)
        for clear in ((60, 60, 1860, 800), (700, 850, 1860, 1040)):
            self.assertLess(brightest(image.crop(clear)), 60)

    def test_the_chart_fills_up_to_where_the_ride_is(self):
        image = self.shown("chart", miles=(1.5, 1.6))

        orange, pale = image.getpixel((500, 1025)), image.getpixel((1500, 1025))
        self.assertGreater(orange[1], 60)
        self.assertGreater(orange[0] - orange[2], 120)
        self.assertLess(abs(pale[1] - pale[2]), 30)
        self.assertLess(brightest(image.crop((60, 60, 1860, 800))), 60)

    def test_the_sheet_shows_it_too(self):
        make_sheet(self.wide({"source": "still.mp4", "start": 0, "miles": [.5, .6], "gauge": "chart"}),
                   self.root / "sheet.jpg")

    def test_a_new_profile_makes_only_the_shots_that_show_it_again(self):
        settings = self.wide({"seconds": .5, "miles": [.5, .6], "gauge": "grade"}, {"seconds": .5})
        make_video(settings, self.out)
        before = set(self.segments())
        (self.root / "profile.json").write_text(json.dumps(HILL | {"grades": [1, 1, 1, 1]}))
        make_video(settings, self.out)

        self.assertEqual(len(before & set(self.segments())), 1)

    def test_problems_are_explained(self):
        good = {"miles": [.5, .6], "gauge": "grade"}
        for shot, message in (
            ({"gauge": "grade"}, "shot s0: a gauge needs miles"),
            (good | {"gauge": "speed"}, "shot s0: speed is not a gauge; use grade or chart"),
            (good | {"miles": [1]}, "shot s0: miles are where the shot starts and ends"),
            (good | {"kind": "photo", "source": "photo.jpg"}, "shot s0: only clips can have a gauge"),
        ):
            with self.subTest(message), self.assertRaisesRegex(VideoError, message):
                make_video(self.wide(shot), self.out)
        with self.assertRaisesRegex(VideoError, "shot s0: a gauge needs a profile"):
            make_video(SourcesTest.wide(self, good), self.out)
        with self.assertRaisesRegex(VideoError, "shot s0: an upright video has no gauges"):
            make_video(self.settings(good, profile="profile.json"), self.out)


def brightest(image):
    """The highest level that any pixel has in all three colors."""
    return max(min(pixel) for pixel in image.get_flattened_data())


if __name__ == "__main__":
    unittest.main()
