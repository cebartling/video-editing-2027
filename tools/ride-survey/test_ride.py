import struct
import tempfile
import unittest
from pathlib import Path

import numpy as np

import ride
from ride import Ride, SurveyError

NORTH = 1 / 111320  # degrees in a meter


def make_ride(*pieces):
    """Pieces are start second, seconds, meters a second northward, and height climbed in meters a second."""
    rows, place, height = [], 0.0, 1000.0
    for start, seconds, speed, climb in pieces:
        for second in range(seconds):
            rows.append((start + second, place * NORTH, -108, place, height, speed))
            place, height = place + speed, height + climb
    times, lats, lons, meters, heights, speeds = np.array(rows, float).T
    return Ride(times, lats, lons, meters / ride.METERS_PER_MILE, heights, speeds)


def write_fit(path, rows, start=1_000_000_000):
    """A small FIT file. Rows are second, latitude, longitude, meters, height and speed."""
    fields = [(253, 4, 0x86), (0, 4, 0x85), (1, 4, 0x85), (5, 4, 0x86), (2, 2, 0x84), (6, 2, 0x84)]
    body = struct.pack("<BBBHB", 0x40, 0, 0, 20, len(fields)) + b"".join(bytes(field) for field in fields)
    for second, lat, lon, meters, height, speed in rows:
        place = [0x7FFFFFFF if value is None else round(value * 2 ** 31 / 180) for value in (lat, lon)]
        body += struct.pack("<BIiiIHH", 0, start + second, *place, round(meters * 100), round((height + 500) * 5),
                            round(speed * 1000))
    header = struct.pack("<BBHI4s", 14, 0x20, 2100, len(body), b".FIT")
    header += struct.pack("<H", checksum(header))
    Path(path).write_bytes(header + body + struct.pack("<H", checksum(header + body)))


def checksum(data):
    table = [0x0000, 0xCC01, 0xD801, 0x1400, 0xF001, 0x3C00, 0x2800, 0xE401,
             0xA001, 0x6C00, 0x7800, 0xB401, 0x5000, 0x9C01, 0x8801, 0x4400]
    crc = 0
    for byte in data:
        for part in (byte & 0xF, byte >> 4):
            crc = (crc >> 4) & 0xFFF ^ table[crc & 0xF] ^ table[part]
    return crc


class ReadTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_joins_the_files_of_a_day_by_time_and_carries_the_miles_on(self):
        write_fit(self.root / "b.fit", [(n, 38 + n * NORTH, -108, n, 1500, 1) for n in range(0, 1610)])
        write_fit(self.root / "a.fit", [(n, 38.1, -108, n, 1500, 1) for n in range(5000, 6610)])
        joined = ride.read_rides([self.root / "a.fit", self.root / "b.fit"])

        self.assertTrue((np.diff(joined.times) > 0).all())
        self.assertAlmostEqual(joined.lats[0], 38, places=5)
        self.assertAlmostEqual(joined.miles[1609], 1, places=2)
        self.assertAlmostEqual(joined.miles[-1], 1 + 6609 / ride.METERS_PER_MILE, places=2)
        self.assertAlmostEqual(joined.heights[0], 1500)
        self.assertEqual(joined.times[0], 631065600 + 1_000_000_000)

    def test_a_record_without_a_fix_gets_a_place_between_its_neighbors(self):
        write_fit(self.root / "a.fit", [(0, 38, -108, 0, 1500, 1), (1, None, None, 1, 1500, 1),
                                        (2, 38.002, -108, 2, 1500, 1)])

        self.assertAlmostEqual(ride.read_rides([self.root / "a.fit"]).lats[1], 38.001, places=5)

    def test_says_what_is_wrong(self):
        rows = [(n, 38, -108, n, 1500, 1) for n in range(9)]
        write_fit(self.root / "a.fit", rows)
        write_fit(self.root / "b.fit", rows)
        write_fit(self.root / "indoor.fit", [(0, None, None, 0, 1500, 1)])
        (self.root / "bad.fit").write_text("not fit")
        for names, message in ((["a.fit", "b.fit"], "a.fit and b.fit overlap"), (["bad.fit"], "bad.fit"),
                               (["gone.fit"], "gone.fit"), (["indoor.fit"], "indoor.fit has no places")):
            with self.subTest(message), self.assertRaisesRegex(SurveyError, message):
                ride.read_rides([self.root / name for name in names])


class RideTest(unittest.TestCase):
    def test_a_pause_in_one_place_is_a_stop_and_one_that_moved_is_missing(self):
        stopped = make_ride((0, 100, 5, 0), (400, 100, 5, 0))
        self.assertEqual([gap.missing for gap in stopped.gaps], [False])

        moved = make_ride((0, 100, 5, 0), (100, 1, 900, 0), (900, 100, 5, 0))
        climbed = make_ride((0, 100, 5, 0), (100, 1, 5, 80), (900, 100, 5, 0))
        self.assertEqual([gap.missing for gap in moved.gaps + climbed.gaps], [True, True])
        self.assertAlmostEqual(moved.gaps[0].meters, 900, delta=6)

    def test_there_is_no_mile_outside_the_ride_or_where_it_is_missing(self):
        moved = make_ride((0, 100, 5, 0), (100, 1, 900, 0), (900, 100, 5, 0))

        self.assertAlmostEqual(moved.mile_at(50), 250 / ride.METERS_PER_MILE)
        self.assertEqual([moved.mile_at(when) for when in (-100, 500, 5000)], [None] * 3)

    def test_moving_needs_a_record_close_by(self):
        paused = make_ride((0, 100, 5, 0), (100, 50, .2, 0), (400, 100, 5, 0))

        self.assertEqual(paused.moving_at(np.array([50, 120, 300, 450, 900])).tolist(),
                         [True, False, False, True, False])

    def test_finds_long_stops(self):
        rested = make_ride((0, 300, 5, 0), (300, 300, 0, 0), (600, 300, 5, 0), (1300, 300, 5, 0))

        self.assertEqual([(round(stop.start, -1), round(stop.end - stop.start, -1)) for stop in rested.stops()],
                         [(290, 310), (890, 410)])

    def test_compares_with_a_planned_route(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        planned = Path(folder.name) / "plan.gpx"
        ridden = make_ride((0, 1000, 5, 0))
        half = ridden.lats[500]
        planned.write_text('<gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>'
                           f'<trkpt lat="0" lon="-108"/><trkpt lat="{half}" lon="-108"/></trkseg></trk></gpx>')
        on_route, away = ridden.compare(planned)

        self.assertAlmostEqual(on_route, .53, delta=.04)
        self.assertEqual(len(away), 1)
        self.assertAlmostEqual(away[0][0], ridden.miles[530], delta=.12)
        self.assertAlmostEqual(away[0][1], ridden.miles[-1], delta=.1)

    def test_writes_a_gpx_with_times(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        out = Path(folder.name) / "route.gpx"
        make_ride((0, 3, 5, 0)).write_gpx(out)

        self.assertEqual(out.read_text().count("<trkpt"), 3)
        self.assertIn("<time>1970-01-01T00:00:02Z</time>", out.read_text())


if __name__ == "__main__":
    unittest.main()
