import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

import relief
from ground import MapError
from relief import Frame, Relief

FRAME = Frame((-12000000, 4500000, -11961600, 4521600))  # 38.4 by 21.6 km, so a unit is 10 m


def save_terrain(folder, closeup=None, tall=None):
    """Dark ground, with a lighter close-up, that rises 1 m for each unit east."""
    folder.mkdir()
    np.save(folder / "heights.npy", np.tile(np.arange(0, 3840, 10, dtype="f4"), (216, 1)))
    Image.new("RGB", (384, 216), (60, 60, 60)).save(folder / "relief.png")
    if closeup:
        Image.new("RGB", (200, 200), (90, 90, 90)).save(folder / "closeup.png")
    if tall:
        Image.new("RGB", (160, 320), (120, 120, 120)).save(folder / "tall.png")
    (folder / "frame.json").write_text(json.dumps({"frame": FRAME.bounds, "closeup": closeup, "tall": tall}))


class FrameTest(unittest.TestCase):
    def test_places_fall_inside_a_3840_by_2160_picture(self):
        (lat, lon) = FRAME.lat_lon(np.array([960., 540]))
        x, y = FRAME.units([lat], [lon])[0]

        self.assertAlmostEqual(x, 960, places=3)
        self.assertAlmostEqual(y, 540, places=3)

    def test_fits_around_routes_with_room_to_spare(self):
        frame = Frame.around([38, 38.2], [-108.3, -108])
        points = frame.units([38, 38.2], [-108.3, -108])

        self.assertTrue((points > 200).all() and (points[:, 0] < 3640).all() and (points[:, 1] < 1960).all())
        west, south, east, north = frame.bounds
        self.assertAlmostEqual((east - west) / (north - south), 16 / 9)


class ReliefTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "terrain"

    def test_a_view_puts_its_center_in_the_middle(self):
        save_terrain(self.folder)
        image, place = Relief(self.folder).view((1000, 800), 960, (480, 270))

        self.assertEqual(image.size, (480, 270))
        self.assertEqual(place(np.array([1000, 800])).tolist(), [240, 135])

    def test_a_view_stays_inside_the_frame(self):
        save_terrain(self.folder)
        _, place = Relief(self.folder).view((0, 0), 960, (480, 270))

        self.assertEqual(place(np.array([0, 0])).tolist(), [0, 0])

    def test_uses_the_closeup_only_when_zoomed_in(self):
        save_terrain(self.folder, [500, 500, 1500, 1200])
        land = Relief(self.folder, [500, 500, 1500, 1200])
        near, between, far, outside = (land.view(*view, (480, 270))[0].getpixel((240, 135))[0]
                                       for view in (((1000, 800), 500), ((1000, 850), 750), ((1000, 850), 950),
                                                    ((3000, 800), 500)))

        self.assertEqual((near, far, outside), (90, 60, 60))
        self.assertTrue(60 < between < 90)

    def test_a_tall_view_uses_its_own_ground_which_can_reach_outside_the_frame(self):
        area = {"area": [1000, -1000, 2600, 2200]}
        save_terrain(self.folder, tall=area)
        image, place = Relief(self.folder, tall=area).view((1800, 0), 900, (270, 480), "tall")

        self.assertEqual((image.size, image.getpixel((135, 240))[0]), ((270, 480), 120))
        self.assertEqual(place(np.array([1800, 0])).tolist(), [135, 240])

    def test_a_tall_view_needs_an_area(self):
        save_terrain(self.folder)

        with self.assertRaisesRegex(MapError, "tall"):
            Relief(self.folder).view((1800, 0), 900, (270, 480), "tall")
        with self.assertRaisesRegex(MapError, "fetch"):
            Relief(self.folder, tall={"area": [0, 0, 100, 100]})

    def test_reads_heights(self):
        save_terrain(self.folder)

        self.assertEqual(Relief(self.folder).heights(np.array([[1000, 500], [2000, 500]])).tolist(), [1000, 2000])

    def test_asks_for_a_fetch_when_the_ground_is_missing_or_the_closeup_moved(self):
        with self.assertRaisesRegex(MapError, "fetch"):
            Relief(self.folder)
        save_terrain(self.folder)
        with self.assertRaisesRegex(MapError, "fetch"):
            Relief(self.folder, [0, 0, 100, 100])

    def test_colors_follow_height(self):
        heights = np.zeros((90, 160), "f4")
        heights[:, 80:] = 1000
        picture = relief.paint(heights, 10, [[0, [0, 200, 0]], [1000, [200, 0, 0]]])

        self.assertGreater(picture[45, 40, 1], picture[45, 40, 0])
        self.assertGreater(picture[45, 120, 0], picture[45, 120, 1])
