import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

import join
from ride import METERS_PER_DEGREE, METERS_PER_MILE
from test_ride import make_ride


@dataclass
class Photo:
    start: float
    place: tuple


def spot(east, north):
    """A place this many meters from the start of the ride."""
    return north / METERS_PER_DEGREE, -108 + east / METERS_PER_DEGREE


class JoinTest(unittest.TestCase):
    """The ride goes 500 m north, is not recorded from there to 1,500 m north, and then carries on.

    The planned route goes 600 m east and back in between, which makes the missing stretch 2,200 m.
    """
    corners = (0, -50), (0, 600), (600, 600), (600, 1200), (0, 1200), (0, 2100)
    length = 100 + 600 + 600 + 600 + 300

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.ride = make_ride((0, 100, 5, 0), (100, 1, 1000, 0), (4000, 100, 5, 0))
        # The bike computer did not measure the missing stretch.
        self.ride.miles[101:] -= 1000 / METERS_PER_MILE

    def plan(self, corners=None):
        points = "".join('<trkpt lat="{}" lon="{}"/>'.format(*spot(*corner)) for corner in corners or self.corners)
        path = self.root / "plan.gpx"
        path.write_text(f'<gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>{points}</trkseg></trk></gpx>')
        return path

    def test_follows_the_planned_route_across_the_missing_stretch(self):
        filled, fills = join.fill(self.ride, self.plan(), [])

        self.assertAlmostEqual(fills[0].meters, self.length, delta=2)
        self.assertAlmostEqual(filled.miles[-1] - self.ride.miles[-1], self.length / METERS_PER_MILE, delta=.005)
        self.assertEqual(filled.miles[50], self.ride.miles[50])
        self.assertEqual(sum(row.record is None for row in filled.line), 4)

    def test_a_route_ridden_the_other_way_works_too(self):
        filled, fills = join.fill(self.ride, self.plan(self.corners[::-1]), [])

        self.assertAlmostEqual(fills[0].meters, self.length, delta=2)
        added = [row.lat for row in filled.line if row.record is None]
        self.assertEqual(added, sorted(added))

    def test_photos_say_when_the_ride_was_where(self):
        photos = [Photo(1000, spot(300, 610)), Photo(2000, spot(600, 900)), Photo(3000, spot(3000, 900)),
                  Photo(3500, None), Photo(50, spot(0, 250))]
        filled, fills = join.fill(self.ride, self.plan(), photos)
        start = filled.miles[100]

        for time, meters in ((1000, 400), (1500, 700), (2000, 1000)):
            self.assertAlmostEqual(filled.mile_at(time) - start, meters / METERS_PER_MILE, delta=.01)
        self.assertTrue(filled.guessed_at(1500))
        self.assertFalse(filled.guessed_at(50))
        self.assertEqual([round(meters, -1) for meters in fills[0].photos], [10, 0, 2400])

    def test_leaves_a_stretch_that_does_not_meet_the_route(self):
        filled, fills = join.fill(self.ride, self.plan([(5000, 0), (5000, 3000)]), [])

        self.assertIsNone(fills[0].meters)
        self.assertEqual(filled.miles[-1], self.ride.miles[-1])
        self.assertIsNone(filled.mile_at(1500))

    def test_the_gpx_says_which_points_were_not_recorded(self):
        filled, _ = join.fill(self.ride, self.plan(), [])
        filled.write_gpx(self.root / "route.gpx")
        lines = [line for line in (self.root / "route.gpx").read_text().splitlines() if "<trkpt" in line]

        planned = [line for line in lines if "<src>planned route</src>" in line]
        self.assertEqual((len(lines), len(planned)), (len(self.ride.times) + 4, 4))
        self.assertNotIn("<time>", "".join(planned))
        self.assertEqual("".join(lines).count("<time>"), len(self.ride.times))

    def test_draws_a_picture_to_check(self):
        photo = Photo(1000, spot(300, 610))
        filled, _ = join.fill(self.ride, self.plan(), [photo])
        join.draw(filled, self.plan(), [photo], self.root / "joined.png")

        with Image.open(self.root / "joined.png") as image:
            colors = {color for _, color in image.getcolors(100000)}
        self.assertTrue({join.RECORDED, join.FILLED, join.PLANNED, join.PHOTO} <= colors)


if __name__ == "__main__":
    unittest.main()
