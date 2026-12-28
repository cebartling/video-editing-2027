import struct
import unittest
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import camera
import gpmf
from camera import Clip
from test_ride import NORTH, make_ride

EPOCH = datetime(2000, 1, 1, tzinfo=timezone.utc).timestamp()


def item(key, kind, size, count, data):
    return key.encode() + struct.pack(">BBH", ord(kind) if kind else 0, size, count) + data + bytes(-len(data) % 4)


def group(key, *items):
    data = b"".join(items)
    return item(key, "", 1, len(data), data)


def second(g=1.0, bump=0.0, place=None, fix=3, dop=1.5):
    """One second of telemetry: 20 readings of the motion sensor, and maybe one GPS reading at this UTC time."""
    readings = np.full((20, 3), 0)
    readings[:, 2] = round(g * 9.81 * 100)
    readings[7, 2] = round((g + bump) * 9.81 * 100)
    streams = [group("STRM", item("SCAL", "s", 2, 1, struct.pack(">h", 100)),
                     item("ACCL", "s", 6, 20, readings.astype(">i2").tobytes()))]
    if place:
        days, seconds = divmod(place - EPOCH, 86400)
        scale = (10 ** 7, 10 ** 7, 1000, 1000, 100, 1, 1000, 100, 1)
        streams.append(group("STRM", item("SCAL", "l", 4, 9, struct.pack(">9i", *scale)),
                             item("GPS9", "?", 32, 1, struct.pack(">7i2H", 38 * 10 ** 7, -108 * 10 ** 7, 0, 0, 0,
                                                                 int(days), round(seconds * 1000), round(dop * 100),
                                                                 fix))))
    return group("DEVC", *streams)


def clip(name="GX010001", created=0.0, seconds=60.0, telemetry=()):
    made = Clip(name, "gopro", Path(f"{name}.MP4"), created, seconds, "")
    made.read_motion(b"".join(telemetry))
    return made


class MotionTest(unittest.TestCase):
    def test_reads_the_hardest_hit_and_the_shake_of_each_second(self):
        made = clip(telemetry=[second(), second(bump=3), second()])

        np.testing.assert_allclose(made.peaks, [1, 4, 1], atol=.01)
        self.assertEqual(int(np.argmax(made.shakes)), 1)

    def test_only_a_good_gps_fix_sets_the_time(self):
        good = clip(telemetry=[second(), second(place=1_700_000_001.5), second(place=1_700_000_002.5)])
        self.assertAlmostEqual(good.gps_start, 1_700_000_000, delta=.01)

        for poor in (dict(fix=2), dict(dop=8)):
            self.assertIsNone(clip(telemetry=[second(place=1_700_000_001.5, **poor)]).gps_start)

    def test_stops_at_broken_telemetry(self):
        self.assertEqual(len(gpmf.read(second() + second()[:50])), 1)


class ClockTest(unittest.TestCase):
    def test_uses_the_gps_of_the_clips_that_have_it(self):
        clips = [clip("GX010001", 1032, telemetry=[second()]), clip("GX010002", 2032), clip("GX010003", 9000)]
        clips[0].gps_start, clips[1].gps_start = 1000, 2000
        error = camera.clock_error(clips, None)

        self.assertEqual((error.fast, error.sure), (32, True))
        self.assertIn("GPS in 2 of 3 clips", error.how)

    def test_matches_shake_to_speed_without_gps(self):
        ridden = make_ride((1000, 100, 5, 0), (1100, 60, 0, 0), (1160, 45, 5, 0), (1205, 90, 0, 0), (1295, 200, 5, 0))
        shaken = clip(created=1000 + 23, seconds=400)
        shaken.shakes = np.where(ridden.moving_at(1000 + np.arange(400) + .5), .2, .01)
        shaken.peaks = shaken.shakes
        error = camera.clock_error([shaken], ridden)

        self.assertAlmostEqual(error.fast, 23, delta=1)
        self.assertTrue(error.sure)
        self.assertIn("shake", error.how)

    def test_says_when_it_does_not_know(self):
        steady = clip(created=1000, seconds=30)
        steady.shakes = np.full(30, .1)
        for ridden in (None, make_ride((1000, 600, 5, 0))):
            error = camera.clock_error([steady], ridden)
            self.assertEqual((error.fast, error.sure), (0, False))

    def test_places_clips_on_the_ride_clock(self):
        clips = [clip("GX010001", 1032, 700), clip("GX020001", 1032, 300), clip("GX010002", 5000),
                 clip("GX010003", None)]
        clips[2].gps_start = 4100
        camera.place(clips, 32)

        self.assertEqual([made.start for made in clips], [1000, 1700, 4100, None])


def flown(ridden, created, seconds, fast, ahead=0.0):
    """A drone clip beside the rider, by a clock that is this many seconds fast."""
    made = Clip("dji_0001", "drone", Path("dji_0001.mp4"), created, seconds, "")
    offsets = np.arange(0, seconds, 1 / 3)
    lats = np.interp(created - fast + offsets, ridden.times, ridden.lats) + ahead * NORTH
    made.places = np.column_stack([offsets, lats, np.full(len(offsets), -108)])
    return made


class DroneClockTest(unittest.TestCase):
    RIDE = make_ride((1000, 100, 5, 0), (1160, 200, 4, 0))

    def test_finds_the_clock_from_where_the_drone_flew(self):
        error = camera.drone_clock_error([flown(self.RIDE, 1200, 60, -20, ahead=4), flown(self.RIDE, 1020, 40, -20)],
                                         self.RIDE)

        self.assertAlmostEqual(error.fast, -20, delta=1)
        self.assertTrue(error.sure)
        self.assertIn("2 clips", error.how)

    def test_a_clip_from_a_stop_says_nothing(self):
        for seconds in (5, 30):
            standing = flown(self.RIDE, 1110, seconds, 0)
            self.assertFalse(camera.drone_clock_error([standing], self.RIDE).sure)

        moving = flown(self.RIDE, 1200, 60, 5)
        self.assertIn("1 clip,", camera.drone_clock_error([standing, moving], self.RIDE).how)

    def test_says_when_it_does_not_know(self):
        far, bare = flown(self.RIDE, 1200, 60, 0, ahead=5000), Clip("dji_1", "drone", Path("a"), 1200, 60, "")
        disagree = [flown(self.RIDE, 1200, 60, 0), flown(self.RIDE, 1250, 60, 40)]
        for clips, ridden in (([far], self.RIDE), ([bare], self.RIDE), (disagree, self.RIDE), ([], self.RIDE),
                              (disagree[:1], None)):
            error = camera.drone_clock_error(clips, ridden)
            self.assertEqual((error.fast, error.sure), (0, False))


class CompressedTest(unittest.TestCase):
    def test_names_the_signs_of_a_compressed_copy(self):
        good = dict(width=3840, height=2160, rate=35.0, flight_data=True)
        for changes, signs in (({}, []), ({"width": 1920, "height": 1080}, ["smaller than 4K"]),
                               ({"rate": 8.0}, ["only 8 Mbps"]), ({"flight_data": False}, ["no flight data"])):
            made = Clip("dji_0001", "drone", Path("a"), 0, 60, "", **(good | changes))
            self.assertEqual(camera.signs_of_compression(made), signs)


class ImpactTest(unittest.TestCase):
    def test_ranks_impacts_that_are_not_the_same_moment(self):
        made = clip(seconds=40)
        made.peaks = np.ones(40)
        made.peaks[[5, 7, 30]] = 6, 5, 4

        self.assertEqual([(hit.force, hit.second) for hit in camera.impacts([made], 2)], [(6, 5), (4, 30)])


if __name__ == "__main__":
    unittest.main()
