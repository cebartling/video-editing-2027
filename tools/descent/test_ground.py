import tempfile
import unittest
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

import ground
from ground import FAR_CELL, DescentError, Ground


def flat(height, size=1000):
    return np.full((size, size), height, "f4")


def far(height):
    cells = 2 * ground.FAR_REACH // FAR_CELL
    return np.full((cells, cells), height, "f4")


class GroundTest(unittest.TestCase):
    def test_uses_the_lidar_in_the_middle_and_the_background_outside(self):
        land = Ground(flat(100), far(500))

        self.assertAlmostEqual(float(land.height(500.0, 500.0)), 100)
        self.assertAlmostEqual(float(land.height(-300.0, 500.0)), 500)

    def test_fades_from_one_to_the_other_at_the_edge(self):
        land = Ground(flat(100), far(500))

        self.assertAlmostEqual(float(land.height(60.0, 500.0)), 300, places=3)

    def test_reads_heights_between_grid_points(self):
        slope = np.tile(np.arange(1000, dtype="f4"), (1000, 1))

        self.assertAlmostEqual(float(Ground(slope, far(0)).height(500.5, 500.0)), 500.5, places=3)

    def test_the_background_is_centered_on_the_lidar(self):
        distant = far(0)
        middle = len(distant) // 2
        distant[:, middle + 100:] = 900
        land = Ground(flat(0), distant)

        self.assertEqual(float(land.height(500.0 + 99 * FAR_CELL, 500.0)), 0)
        self.assertEqual(float(land.height(500.0 + 100 * FAR_CELL, 500.0)), 900)

    def test_saves_and_loads(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ground.npz"
            Ground(flat(100), far(500), (10, 20)).save(path)
            land = Ground.load(path)

        self.assertEqual((float(land.height(500.0, 500.0)), land.corner), (100, (10, 20)))

    def test_says_when_the_ground_was_not_downloaded(self):
        with self.assertRaisesRegex(DescentError, "fetch"):
            Ground.load(Path("nowhere/ground.npz"))


class ShadeTest(unittest.TestCase):
    def test_low_and_high_ground_get_their_own_colors(self):
        heights = np.vstack([flat(0), flat(100)])
        colors = ground.shade(heights, 1, 0, 100, ((0, 200, 0), (200, 0, 0)))

        self.assertGreater(colors[300, 500, 1], colors[300, 500, 0])
        self.assertGreater(colors[1700, 500, 0], colors[1700, 500, 1])

    def test_slopes_facing_the_light_are_brighter(self):
        rise = np.tile(np.arange(100, dtype="f4"), (100, 1))
        colors = ((150, 150, 150), (150, 150, 150))
        faces_west, faces_east = (ground.shade(s, 1, 0, 100, colors) for s in (rise, rise[:, ::-1]))

        self.assertGreater(faces_west[50, 50, 0], faces_east[50, 50, 0])


class ReadHeightsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def tile(self, name, west, height):
        path = self.root / name
        with rasterio.open(path, "w", driver="GTiff", width=100, height=100, count=1, dtype="float32",
                           crs="EPSG:26912", transform=from_origin(west, 4000100, 1, 1), nodata=-9999) as file:
            file.write(np.full((100, 100), height, "f4"), 1)
        return str(path)

    def test_joins_neighboring_files(self):
        files = [self.tile("a.tif", 500000, 10), self.tile("b.tif", 500100, 20)]
        heights = ground.read_heights(files, (500050, 4000000, 500150, 4000100), 1, "EPSG:26912")

        self.assertEqual(heights.shape, (100, 100))
        self.assertEqual((heights[50, 10], heights[50, 90]), (10, 20))

    def test_refuses_an_area_with_missing_heights(self):
        with self.assertRaisesRegex(DescentError, "no heights"):
            ground.read_heights([self.tile("a.tif", 500000, 10)], (500050, 4000000, 500150, 4000100), 1, "EPSG:26912")

    def test_names_the_file_it_could_not_read(self):
        with self.assertRaisesRegex(DescentError, "gone.tif"):
            ground.read_heights([str(self.root / "gone.tif")], (0, 0, 10, 10), 1, "EPSG:26912")


class FileNamesTest(unittest.TestCase):
    def test_lidar_files_cover_the_area(self):
        urls = ground.lidar_urls("CO_Example", 12, (699000, 4241000, 701000, 4243000))

        self.assertEqual([url.rsplit("/", 1)[1] for url in urls],
                         ["USGS_1M_12_x69y425_CO_Example.tif", "USGS_1M_12_x70y425_CO_Example.tif"])

    def test_background_files_are_named_by_their_northwest_corner(self):
        urls = ground.background_urls((-108.2, 38.5, -107.9, 38.6))

        self.assertEqual([url.rsplit("/", 1)[1] for url in urls], ["USGS_13_n39w109.tif", "USGS_13_n39w108.tif"])
