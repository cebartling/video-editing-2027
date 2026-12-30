import struct
import tempfile
import unittest
from pathlib import Path

import numpy as np

from ground import MapError
from route import Route, read_route
from test_track import write_gpx

MILE = 1 / 69.0934  # degrees of latitude


def write_fit(path, points):
    """A small FIT file. Points are latitude, longitude, meters and maybe a height; None is a record without a fix."""
    body = struct.pack("<BBBHB", 0x40, 0, 0, 20, 5)
    body += bytes([253, 4, 0x86, 0, 4, 0x85, 1, 4, 0x85, 5, 4, 0x86, 2, 2, 0x84])
    for second, point in enumerate(points):
        lat, lon, meters, *height = point or (None, None, 0)
        place = [0x7FFFFFFF if value is None else round(value * 2 ** 31 / 180) for value in (lat, lon)]
        height = round((height[0] + 500) * 5) if height else 0xFFFF
        body += struct.pack("<BIiiIH", 0, 1_000_000_000 + second, *place, round(meters * 100), height)
    header = struct.pack("<BBHI4s", 14, 0x20, 2100, len(body), b".FIT")
    header += struct.pack("<H", checksum(header))
    path.write_bytes(header + body + struct.pack("<H", checksum(header + body)))


def checksum(data):
    table = [0x0000, 0xCC01, 0xD801, 0x1400, 0xF001, 0x3C00, 0x2800, 0xE401,
             0xA001, 0x6C00, 0x7800, 0xB401, 0x5000, 0x9C01, 0x8801, 0x4400]
    crc = 0
    for byte in data:
        for part in (byte & 0xF, byte >> 4):
            crc = (crc >> 4) & 0xFFF ^ table[crc & 0xF] ^ table[part]
    return crc


class ReadRouteTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_measures_a_gpx_file(self):
        write_gpx(self.root / "ride.gpx", [(n, 38 + MILE * n / 10, -108) for n in range(101)])
        lats, lons, miles = read_route(self.root / "ride.gpx")

        self.assertAlmostEqual(miles[-1], 10, places=1)
        self.assertEqual((lats[0], lons[0]), (38, -108))

    def test_uses_the_bike_computers_own_distance_in_a_fit_file(self):
        write_fit(self.root / "ride.fit", [(38, -108, 0), None, (38.01, -108.02, 1609.34), (38.02, -108.02, 3218.68)])
        lats, lons, miles = read_route(self.root / "ride.fit")

        np.testing.assert_allclose(lats, [38, 38.01, 38.02], atol=1e-6)
        np.testing.assert_allclose(lons, [-108, -108.02, -108.02], atol=1e-6)
        np.testing.assert_allclose(miles, [0, 1, 2], atol=1e-4)

    def test_explains_a_file_it_cannot_read(self):
        (self.root / "bad.fit").write_text("not fit")
        (self.root / "ride.txt").write_text("")

        for name in ("bad.fit", "ride.txt", "missing.gpx", "missing.fit"):
            with self.subTest(name), self.assertRaisesRegex(MapError, name):
                read_route(self.root / name)


class RouteTest(unittest.TestCase):
    route = Route(np.array([[0., 0], [10, 0], [10, 10]]), np.array([0., 1, 3]))

    def test_finds_the_place_at_a_distance(self):
        self.assertEqual(self.route.at(.5).tolist(), [5, 0])
        self.assertEqual(self.route.at(2).tolist(), [10, 5])
        self.assertEqual(self.route.at(99).tolist(), [10, 10])

    def test_a_piece_keeps_the_corners_between_its_ends(self):
        self.assertEqual(self.route.piece(.5, 2).tolist(), [[5, 0], [10, 0], [10, 5]])

    def test_drops_points_that_are_too_close(self):
        crowded = Route.spaced(np.array([[n, 0.] for n in range(101)]), np.arange(101) / 100, .1)

        self.assertLess(len(crowded.points), 15)
        self.assertAlmostEqual(crowded.length, 1)
