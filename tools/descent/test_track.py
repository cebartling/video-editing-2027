import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from ground import DescentError
from track import Track, read_gpx

START = datetime.fromisoformat("2026-01-02T12:00:00-07:00")


def write_gpx(path, points):
    """Points are seconds after START, latitude and longitude."""
    track = "".join(f'<trkpt lat="{lat}" lon="{lon}"><time>{(START + timedelta(seconds=s)).isoformat()}</time></trkpt>'
                    for s, lat, lon in points)
    path.write_text(f'<gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>{track}</trkseg></trk></gpx>')


class ReadGpxTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "ride.gpx"

    def test_reads_times_and_places(self):
        write_gpx(self.path, [(0, 38, -108), (10, 38.1, -108.1)])
        times, lats, lons = read_gpx(self.path)

        self.assertEqual(list(times - START.timestamp()), [0, 10])
        self.assertEqual((list(lats), list(lons)), ([38, 38.1], [-108, -108.1]))

    def test_needs_times(self):
        self.path.write_text('<gpx><trk><trkseg><trkpt lat="1" lon="2"/><trkpt lat="1" lon="2"/></trkseg></trk></gpx>')

        with self.assertRaisesRegex(DescentError, "no times"):
            read_gpx(self.path)

    def test_explains_a_file_that_is_not_gpx(self):
        self.path.write_text("not xml")

        with self.assertRaisesRegex(DescentError, "ride.gpx"):
            read_gpx(self.path)


class TrackTest(unittest.TestCase):
    """A straight track east, dropping one meter in ten."""

    def make(self, x, times=None, start=0, end=None):
        x = np.asarray(x, float)
        times = np.arange(len(x)) * 10. if times is None else np.asarray(times, float)
        return Track(x, np.zeros(len(x)), times, lambda x, y: 1000 - x / 10, start, times[-1] if end is None else end)

    def test_standing_still_adds_no_distance(self):
        wander = [500 + 3 * (-1) ** n for n in range(100)]
        track = self.make([*range(0, 501, 10), *wander, *range(510, 1001, 10)])

        self.assertAlmostEqual(track.distances[-1], 1000, delta=15)

    def test_starts_at_the_top_and_ends_at_the_bottom(self):
        track = self.make(range(0, 1001, 10), start=200, end=800)

        self.assertAlmostEqual(track.place(track.at(0))[0], 200, delta=1)
        self.assertAlmostEqual(track.place(track.at(.5))[0], 500, delta=1)
        self.assertAlmostEqual(track.place(track.at(1))[0], 800, delta=1)

    def test_a_leap_is_spread_out(self):
        # The GPS holds still for a while, then jumps 300 m.
        x = [*range(0, 351, 10), *[350] * 30, *range(650, 1001, 10)]
        track = self.make(x)
        steps = np.diff([track.at(part) for part in np.linspace(0, 1, 481)])

        self.assertLess(steps.max(), 20)
        self.assertGreaterEqual(steps.min(), 0)

    def test_gives_height_in_feet(self):
        track = self.make(range(0, 1001, 10))

        self.assertAlmostEqual(track.feet(500), 950 * 3.28084, delta=1)

    def test_a_piece_has_exact_ends(self):
        track = self.make(range(0, 1001, 10))
        piece = np.transpose(track.piece(123, 456))

        self.assertEqual(piece[0].tolist(), track.place(123).tolist())
        self.assertEqual(piece[-1].tolist(), track.place(456).tolist())

    def test_the_descent_must_be_inside_the_track(self):
        with self.assertRaisesRegex(DescentError, "outside"):
            self.make(range(0, 1001, 10), start=-50)
