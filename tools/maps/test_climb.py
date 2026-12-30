import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

import flat_map
from climb import GROUND_WINDOW, grades, read_climb
from route import METERS_PER_MILE
from test_flat_map import along
from test_relief import save_terrain
from test_route import write_fit
from test_track import write_gpx


class GradesTest(unittest.TestCase):
    MILES = np.arange(0, 5, .01)

    def test_a_steady_climb_has_one_grade_even_at_the_ends(self):
        heights = self.MILES * METERS_PER_MILE * .03

        np.testing.assert_allclose(grades(self.MILES, heights, self.MILES[::50], .1), 3, atol=.01)

    def test_a_single_wrong_height_hardly_matters(self):
        heights = self.MILES * METERS_PER_MILE * -.02
        heights[250] += 1

        self.assertLess(np.abs(grades(self.MILES, heights, self.MILES, .1) + 2).max(), .4)


class ReadClimbTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "ride.fit"

    def test_leaves_out_changes_in_air_pressure_while_stopped(self):
        riding = [(38, -108, meters, 1000 + meters * .02) for meters in range(0, 200, 10)]
        waiting = [(38, -108, 190, 1003.8 + second / 5) for second in range(1, 30)]
        after = [(38, -108, meters, 1009.6 + (meters - 190) * .02) for meters in range(200, 400, 10)]
        write_fit(self.path, riding + waiting + after)
        miles, heights = read_climb(self.path)

        self.assertAlmostEqual(miles[-1], 390 / METERS_PER_MILE, places=3)
        self.assertAlmostEqual(heights[-1] - heights[0], 7.8, delta=.3)

    def test_there_is_none_without_heights(self):
        write_fit(self.path, [(38, -108, 0), (38, -108, 10)])

        self.assertIsNone(read_climb(self.path))
        self.assertIsNone(read_climb(self.path.with_suffix(".gpx")))


class CommandTest(unittest.TestCase):
    def test_writes_miles_heights_and_grades(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write_gpx(root / "ride.gpx", along(500, 1800))
            save_terrain(root / "terrain")
            (root / "maps.json").write_text(json.dumps({"days": ["ride.gpx"], "maps": {"any": {}}}))
            with contextlib.redirect_stdout(io.StringIO()):
                result = flat_map.main(["profile", str(root / "maps.json"), str(root / "profile.json")])
            profile = json.loads((root / "profile.json").read_text())

        self.assertEqual(result, 0)
        self.assertEqual(len({len(profile[key]) for key in ("miles", "feet", "grades")}), 1)
        miles, feet = np.array(profile["miles"]), np.array(profile["feet"])
        middle = len(miles) // 2
        near = np.abs(miles - miles[middle]) <= GROUND_WINDOW / 2
        slope = np.polyfit(miles[near] * 5280, feet[near], 1)[0]
        self.assertAlmostEqual(profile["grades"][middle], 100 * slope, delta=.1)
        self.assertGreater(profile["grades"][middle], 5)


if __name__ == "__main__":
    unittest.main()
