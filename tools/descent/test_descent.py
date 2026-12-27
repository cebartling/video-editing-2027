import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np
from rasterio.warp import transform

import descent
import ground
from descent import Descent
from ground import FAR_CELL, FAR_REACH, DescentError, Ground
from test_track import write_gpx

CORNER = (500000, 4400000)  # nowhere in particular, in UTM zone 12
SETTINGS = {
    "title": "THE HILL",
    "track": "ride.gpx",
    "start": "2026-01-02T12:05:00-07:00",
    "end": "2026-01-02T13:05:00-07:00",
    "lidar": {"project": "XX_Example", "zone": 12, "size": [1600, 1200]},
}


def hillside():
    """Ground that drops 300 m from west to east, with flat land beyond."""
    def height(x):
        return 1500 - np.clip((x - 300) / 1000, 0, 1) * 300

    near = np.tile(height(np.arange(1600.)), (1200, 1)).astype("f4")
    cells = np.arange(2 * FAR_REACH // FAR_CELL) * FAR_CELL - FAR_REACH + 800
    return Ground(near, np.tile(height(cells), (len(cells), 1)).astype("f4"), CORNER)


def count(image, wanted):
    """Pixels close to a color."""
    return int((np.abs(np.asarray(image).astype(int) - wanted) < 40).all(axis=2).sum())


class DescentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        # Seventy minutes east down the slope, a point every ten seconds.
        x = np.linspace(200, 1400, 421)
        lons, lats = transform("EPSG:26912", "EPSG:4326", (CORNER[0] + x).tolist(), [CORNER[1] - 600] * len(x))
        write_gpx(cls.root / "ride.gpx", [(n * 10, lat, lon) for n, (lat, lon) in enumerate(zip(lats, lons))])
        hillside().save(cls.root / "ground.npz")
        cls.settings = cls.write("descent.json")
        cls.wide = Descent(cls.settings, width=480)

    @classmethod
    def write(cls, name, **changes):
        path = cls.root / name
        path.write_text(json.dumps(SETTINGS | changes))
        return path

    def test_the_clock_runs_from_start_to_end(self):
        self.assertEqual([self.wide.time_of_day(t) for t in (0, 11.6, 24)], ["12:05 pm", "12:35 pm", "1:05 pm"])

    def test_midnight_is_written_as_twelve(self):
        path = self.write("night.json", start="2026-01-03T00:05:00+05:00", end="2026-01-03T01:05:00+05:00")

        self.assertEqual(Descent(path, width=480).time_of_day(0), "12:05 am")

    def test_the_camera_starts_wide_moves_in_and_pulls_back(self):
        start, middle, end = (self.wide.camera(t).distance for t in (0, 12, 24))

        self.assertEqual((round(start), round(middle), round(end)), (2050, 720, 2050))

    def test_the_camera_looks_back_up_from_below(self):
        camera = self.wide.camera(12)

        self.assertGreater(camera.position[0], camera.target[0])
        self.assertLess(camera.forward[0], 0)

    def test_a_settings_file_can_change_the_camera(self):
        closer = Descent(self.write("closer.json", camera={"wide": {"close": 400}}), width=480)

        self.assertEqual(round(closer.camera(12).distance), 400)
        self.assertEqual(round(closer.camera(0).distance), 2050)

    def test_an_unknown_camera_setting_is_refused(self):
        with self.assertRaisesRegex(DescentError, "clsoe"):
            Descent(self.write("typo.json", camera={"wide": {"clsoe": 400}}), width=480)

    def test_a_missing_setting_is_named(self):
        path = self.root / "short.json"
        path.write_text(json.dumps({key: value for key, value in SETTINGS.items() if key != "end"}))

        with self.assertRaisesRegex(DescentError, "end"):
            Descent(path, width=480)

    def test_times_need_a_time_zone(self):
        with self.assertRaisesRegex(DescentError, "time zone"):
            Descent(self.write("zone.json", start="2026-01-02T12:05:00"), width=480)

    def test_the_ground_hides_what_is_behind_it(self):
        hole = Descent(self.settings, width=480)
        hole.ground.near[:, :300] = 0
        hole.ground.far[:, :(FAR_REACH - 500) // FAR_CELL] = 0
        camera = hole.camera(12)
        _, depth = hole.landscape(camera)
        rim = camera.position[0] - 300  # the camera looks nearly straight west

        self.assertTrue(((depth > rim * .8) & (depth < rim)).any())
        self.assertFalse(((depth > rim * 1.5) & (depth < rim * 3)).any())

    def test_the_target_is_drawn_where_the_layout_says(self):
        camera = self.wide.camera(12)
        point, distance = camera.project(*(np.array([value]) for value in camera.target))

        self.assertAlmostEqual(point[0][0], 240, places=3)
        self.assertAlmostEqual(point[0][1], 460 / 4, places=3)
        self.assertAlmostEqual(distance[0], 720, places=0)

    def test_the_orange_track_grows(self):
        early, late = (count(self.wide.frame(t), descent.ORANGE) for t in (6, 17))

        self.assertGreater(late, early)

    def test_a_frame_is_the_size_asked_for(self):
        self.assertEqual(self.wide.frame(1).size, (480, 270))
        self.assertEqual(Descent(self.settings, "tall", 270).frame(1).size, (270, 480))

    def test_check_measures_the_movement(self):
        movement = self.wide.movement()

        self.assertEqual(movement["frozen"], 0)
        self.assertLess(movement["dot_most"], 10)
        self.assertGreater(movement["dot_usual"], 1)

    def test_makes_stills_and_a_video(self):
        settings = self.write("short.json", camera={"wide": {"seconds": .5}})
        with contextlib.redirect_stdout(io.StringIO()):
            stills = descent.main(["still", str(settings), "0,0.25", "--width", "320"])
            video = descent.main(["video", str(settings), str(self.root / "out.mp4"), "--width", "320"])

        self.assertEqual((stills, video), (0, 0))
        self.assertTrue((self.root / "stills" / "wide-00.25.jpg").is_file())
        probe = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-show_entries",
                                "stream=width,height,nb_read_packets,color_space", "-of", "json", self.root / "out.mp4"],
                               capture_output=True, check=True)
        self.assertEqual(json.loads(probe.stdout)["streams"],
                         [{"width": 320, "height": 180, "color_space": "bt709", "nb_read_packets": "12"}])

    def test_a_problem_is_explained_without_a_traceback(self):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            result = descent.main(["check", str(self.root / "missing.json")])

        self.assertEqual(result, 1)
        self.assertIn("missing.json", errors.getvalue())

    def test_fetch_asks_for_the_area_around_the_descent(self):
        asked = []
        original, ground.fetch = ground.fetch, lambda *args: asked.append(args) or hillside()
        self.addCleanup(setattr, ground, "fetch", original)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(descent.main(["fetch", str(self.settings)]), 0)

        (x, y), size, project, zone = asked[0]
        self.assertAlmostEqual(x, CORNER[0] + 800, delta=1)
        self.assertAlmostEqual(y, CORNER[1] - 600, delta=1)
        self.assertEqual((size, project, zone), ([1600, 1200], "XX_Example", 12))
