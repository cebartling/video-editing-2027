import tempfile
import unittest
from pathlib import Path

from PIL import Image

import rough_map
from rough_map import MapError, RoughMap

MILE = 1 / 69.0934  # degrees of latitude


def write_gpx(path, points):
    track = "".join(f'<trkpt lat="{lat}" lon="{lon}"><ele>1</ele></trkpt>' for lat, lon in points)
    path.write_text(f'<gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>{track}</trkseg></trk></gpx>')


def count(image, wanted):
    """Pixels close to a color."""
    return sum(all(abs(a - b) < 40 for a, b in zip(pixel, wanted)) for pixel in image.get_flattened_data())


class RoughMapTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        # Ten miles straight north, then another ten.
        write_gpx(self.root / "one.gpx", [(38 + MILE * n / 10, -108) for n in range(101)])
        write_gpx(self.root / "two.gpx", [(38 + MILE * n / 10, -108) for n in range(100, 201)])
        Image.new("RGB", (400, 300), (0, 0, 255)).save(self.root / "photo.png")

    def make(self, seconds=10, **settings):
        return RoughMap({"route": ["one.gpx"]} | settings, self.root, seconds)

    def test_measures_the_route_in_miles(self):
        self.assertAlmostEqual(self.make().miles, 10, places=1)

    def test_joins_several_files_into_one_route(self):
        self.assertAlmostEqual(self.make(route=["one.gpx", "two.gpx"]).miles, 20, places=1)

    def test_the_dot_rides_the_whole_route_unless_told_otherwise(self):
        route = self.make()

        self.assertAlmostEqual(route.mile_at(0), 0)
        self.assertAlmostEqual(route.mile_at(5), 5, places=1)
        self.assertAlmostEqual(route.mile_at(10), 10, places=1)

    def test_the_dot_follows_its_times_and_waits_outside_them(self):
        route = self.make(dot=[[1, 2], [3, 4], [5, 4], [6, 8]])

        self.assertEqual([route.mile_at(t) for t in (0, 2, 4, 5.5, 9)], [2, 3, 4, 6, 8])

    def test_the_orange_route_grows(self):
        route = self.make()
        early, late = (count(route.frame(t), rough_map.ORANGE) for t in (2, 8))

        self.assertGreater(late, early * 2)

    def test_the_view_fits_the_part_the_dot_rides(self):
        whole, part = self.make(dot=[[0, 0], [10, 10]]), self.make(dot=[[0, 4], [10, 6]])

        self.assertGreater(part.scale, whole.scale * 3)

    def test_the_view_makes_room_for_earlier_days(self):
        alone, after = self.make(route=["two.gpx"]), self.make(route=["two.gpx"], earlier=["one.gpx"])

        self.assertLess(after.scale, alone.scale)

    def test_a_callout_shows_its_photo_only_at_its_time(self):
        route = self.make(callouts=[{"title": "The creek", "source": "photo.png", "mile": 3, "from": 2, "to": 4}])
        blue = [count(route.frame(t), (0, 0, 255)) for t in (1.5, 3, 4.5)]

        self.assertEqual((blue[0], blue[2]), (0, 0))
        self.assertGreater(blue[1], 10000)

    def test_a_callout_can_be_a_jpeg(self):
        Image.new("RGB", (400, 300), (0, 0, 255)).save(self.root / "photo.jpg")
        route = self.make(callouts=[{"title": "", "source": "photo.jpg", "mile": 3, "from": 2, "to": 4}])

        self.assertGreater(count(route.frame(3), (0, 0, 255)), 10000)

    def test_draws_no_more_points_than_the_picture_can_show(self):
        write_gpx(self.root / "dense.gpx", [(38 + MILE * n / 1000, -108) for n in range(10001)])
        route = self.make(route=["dense.gpx"])

        self.assertLessEqual(len(route.points), rough_map.HEIGHT)
        self.assertAlmostEqual(route.miles, 10, places=1)

    def test_a_callout_can_be_only_words(self):
        plain = self.make()
        route = self.make(callouts=[{"title": "Lunch", "mile": 3, "from": 2, "to": 4}])

        self.assertGreater(count(route.frame(3), rough_map.PAPER), count(plain.frame(3), rough_map.PAPER) + 1000)

    def test_says_what_is_wrong(self):
        (self.root / "empty.gpx").write_text("<gpx/>")
        (self.root / "broken.gpx").write_text("<gpx>")
        for settings, message in (
            ({"route": []}, "no route"),
            ({"route": ["gone.gpx"]}, "gone.gpx not found"),
            ({"route": ["empty.gpx"]}, "empty.gpx has no track"),
            ({"route": ["broken.gpx"]}, "broken.gpx is not a GPX file"),
            ({"dot": [[3, 1], [2, 5]]}, "dot times"),
            ({"callouts": [{"title": "", "source": "gone.jpg", "mile": 1, "from": 1, "to": 2}]}, "gone.jpg not found"),
        ):
            with self.subTest(message), self.assertRaisesRegex(MapError, message):
                self.make(**settings)


if __name__ == "__main__":
    unittest.main()
