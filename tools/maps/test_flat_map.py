import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

import drawing
import flat_map
from flat_map import Ride
from ground import MapError
from test_relief import FRAME, save_terrain
from test_track import write_gpx

BLUE = (0, 0, 255)


def along(first, last, y=1000):
    """A GPX track straight across the frame, in map units."""
    return [(n, *FRAME.lat_lon(np.array([x, y]))) for n, x in enumerate(np.linspace(first, last, 200))]


def count(image, wanted):
    """Pixels close to a color."""
    return int((np.abs(np.asarray(image).astype(int) - wanted) < 40).all(axis=2).sum())


OVERVIEW = {
    "type": "overview", "seconds": 12, "title": "DAY 2", "subtitle": "Here to there", "date": "Today", "facts": "Far",
    "view": {"from": [1920, 1080, 3840], "to": [2400, 1000, 2000], "start": 6, "length": 4},
    "title_out": 5, "earlier": {"start": 2, "length": 2, "fade": 5}, "today": {"start": 6, "length": 4},
    "names": {"hill": 1}, "places": [{"text": "START", "day": 1, "part": 0, "in": 2, "offset": [20, 0], "anchor": "lm"}],
}
FOLLOW = {
    "type": "follow", "seconds": 8, "heading": "THE RIM", "dot": [[1, 1], [4, 5], [5, 5], [7, 8]],
    "start": [2400, 1000, 1500], "width": 800,
    "callouts": [{"title": "A view", "source": "photo.png", "mile": 5, "from": 3, "to": 5}],
}
TRIP = {
    "type": "trip", "seconds": 10, "title": "ALL OF IT", "facts": "2 days", "date": "This week",
    "view": {"from": [1920, 1080, 3800], "to": [1920, 1080, 3840], "start": 0, "length": 10},
    "pictures": [{"source": "photo.png", "at": [100, 100], "caption": "Day 1"},
                 {"source": "photo.png", "at": [1300, 100], "caption": "Day 2"}],
}
DAY = {
    "type": "day", "seconds": 9, "title": "DAY 2", "subtitle": "Here to there", "stops": ["FIRST", "SECOND", "THIRD"],
    "dot": [[1, 0], [3, 5], [6, 5], [8, 40]], "names": [], "callouts": FOLLOW["callouts"],
}
TALL_AREA = {"area": [500, -1000, 3300, 3400]}
TALL_OVERVIEW = {
    "type": "overview", "shape": "tall", "seconds": 9, "title": "33 MILES", "facts": "All of them far",
    "view": {"from": [1900, 1000, 2400], "to": [1900, 1000, 2300], "start": 0, "length": 9},
    "earlier": {"start": 0.3, "length": 2, "fade": 3}, "today": {"start": 4, "length": 4}, "names": {"hill": 1},
    "places": [{"text": "START", "day": 1, "part": 0, "in": 0.1, "offset": [20, 26], "anchor": "ra"}],
    "locator": {"title": "THE HILLS", "subtitle": "Somewhere", "outline": [[41, -110], [41, -103], [37, -103], [37, -110]]},
}
TALL_FOLLOW = {key: value for key, value in FOLLOW.items() if key != "names"} | {
    "shape": "tall", "start": [1900, 1000, 1200], "width": 600}
TALL_TRIP = TRIP | {
    "shape": "tall", "view": {"from": [1900, 1000, 2200], "to": [1900, 1000, 2200], "start": 0, "length": 1},
    "pictures": [{"source": "photo.png", "at": at, "caption": "Day"} for at in ([60, 1300], [700, 600])]}


class FlatMapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        write_gpx(cls.root / "one.gpx", along(500, 1800))
        write_gpx(cls.root / "two.gpx", along(1800, 3300))
        Image.new("RGB", (400, 300), BLUE).save(cls.root / "photo.png")
        save_terrain(cls.root / "terrain", tall=TALL_AREA)
        cls.settings = cls.write("maps.json")
        cls.ride = Ride(cls.settings, 480)

    @classmethod
    def write(cls, name, maps=None, **changes):
        path = cls.root / name
        path.write_text(json.dumps({
            "days": ["one.gpx", "two.gpx"], "tall": TALL_AREA,
            "start": {"text": "HERE"}, "finish": {"text": "THERE"},
            "names": {"hill": {"text": "HILL", "at": list(FRAME.lat_lon(np.array([2400, 700]))), "kind": "peak"}},
            "maps": maps or {"tour": OVERVIEW, "rim": FOLLOW, "trip": TRIP, "tall-tour": TALL_OVERVIEW,
                             "tall-rim": TALL_FOLLOW, "tall-trip": TALL_TRIP},
        } | changes))
        return path

    def variant(self, base, width=480, **changes):
        settings = {key: value for key, value in (base | changes).items() if value is not None}
        return Ride(self.write("variant.json", {"map": settings}), width).map("map")

    def test_every_type_draws_the_size_asked_for(self):
        for name in ("tour", "rim", "trip"):
            with self.subTest(name):
                self.assertEqual(self.ride.map(name).frame(3).size, (480, 270))

    def test_tall_maps_are_upright(self):
        tall = Ride(self.settings, 270)
        for name in ("tall-tour", "tall-rim", "tall-trip"):
            with self.subTest(name):
                self.assertEqual(tall.map(name).frame(3).size, (270, 480))
        self.assertEqual(Ride(self.settings).map("tall-rim").size, (1080, 1920))

    def test_an_unknown_shape_is_refused(self):
        with self.assertRaisesRegex(MapError, "square"):
            self.variant(FOLLOW, shape="square")

    def test_tall_overview_draws_the_days_and_the_locator(self):
        tour = Ride(self.settings, 270).map("tall-tour")
        with_locator, without = tour.frame(2), self.variant(TALL_OVERVIEW, 270, locator=None).frame(2)
        corner = (0, 340, 130, 400)

        self.assertGreater(count(tour.frame(2.6), drawing.ORANGE), 50)
        self.assertGreater(count(tour.frame(8.5), drawing.ORANGE), count(tour.frame(4), drawing.ORANGE))
        self.assertGreater(count(with_locator.crop(corner), drawing.WHITE), count(without.crop(corner), drawing.WHITE))

    def test_tall_follow_puts_callouts_in_the_middle(self):
        rim = Ride(self.settings, 270).map("tall-rim")
        blue = (np.abs(np.asarray(rim.frame(4)).astype(int) - BLUE) < 40).all(axis=2)

        self.assertGreater(blue.sum(), 5000)
        self.assertAlmostEqual(np.nonzero(blue)[1].mean(), 135, delta=3)
        self.assertEqual(count(rim.frame(2), BLUE), 0)

    def test_tall_trip_draws_every_day_and_its_picture(self):
        trip = Ride(self.settings, 270).map("tall-trip")

        self.assertGreater(count(trip.frame(5), BLUE), count(trip.frame(1.6), BLUE) * 1.8)

    def test_several_headings_take_turns(self):
        base = {key: value for key, value in FOLLOW.items() if key != "heading"}
        headings = [{"text": "ONE", "from": 0, "to": 3}, {"text": "TWO", "from": 4, "to": 7}]
        for shape in (FOLLOW, TALL_FOLLOW):
            rim = self.variant({**shape, **base, "shape": shape.get("shape", "wide"), "start": shape["start"]},
                               270, heading=None, headings=headings)
            shown = [[word[0] for word in rim.heading_words(t) if word[-1] > .5] for t in (2, 3.8, 5.5)]

            self.assertEqual(shown, [["ONE"], [], ["TWO"]])

    def test_overview_draws_the_earlier_days_then_fades_them(self):
        tour = self.ride.map("tour")
        none, drawn, faded, today = (count(tour.frame(t), drawing.ORANGE) for t in (0.4, 4.5, 6.4, 11.5))

        self.assertGreater(drawn, none + 50)
        self.assertLess(faded, drawn / 2)
        self.assertGreater(today, faded + 50)

    def test_the_first_place_dims_with_the_earlier_days(self):
        tour = self.ride.map("tour")
        before, after = (tour.signs(lambda points: np.array([200., 100]), t)[0][-1] for t in (4.5, 7))

        self.assertEqual((before, round(after, 2)), (1, .65))

    def test_overview_works_on_the_first_day(self):
        first = self.write("first.json", {"map": OVERVIEW}, days=["one.gpx"])
        tour = Ride(first, 480).map("map")

        self.assertGreater(count(tour.frame(11), drawing.ORANGE), 50)

    def test_overview_can_start_from_black(self):
        dark = self.variant(OVERVIEW, from_black=True)

        self.assertEqual(max(dark.frame(0).get_flattened_data()), (0, 0, 0))
        self.assertGreater(min(self.ride.map("tour").frame(0).getpixel((5, 5))), 0)

    def test_follow_moves_the_dot_and_waits(self):
        rim = self.ride.map("rim")

        np.testing.assert_allclose([rim.mile(t) for t in (0, 2.5, 4.5, 8)], [1, 3, 5, 8], atol=.4)

    def test_follow_zooms_from_its_start_to_its_width(self):
        rim = self.ride.map("rim")

        self.assertAlmostEqual(rim.camera(0)[1], 1500)
        self.assertAlmostEqual(rim.camera(6)[1], 800)

    def test_follow_shows_a_callout_only_at_its_time(self):
        rim = self.ride.map("rim")
        before, during, after = (count(rim.frame(t), BLUE) for t in (2.5, 4, 5.5))

        self.assertEqual((before, after), (0, 0))
        self.assertGreater(during, 3000)

    def test_follow_can_leave_out_the_elevation_strip_and_its_words(self):
        for base, width, band in ((FOLLOW, 480, (0, 210, 480, 270)), (TALL_FOLLOW, 270, (0, 320, 270, 380))):
            with self.subTest(base.get("shape", "wide")):
                with_strip = self.variant(base, width).frame(7)
                plain = self.variant(base, width, strip=False)

                for color in (drawing.ORANGE, drawing.WHITE):
                    self.assertGreater(count(with_strip.crop(band), color), 20)
                    self.assertEqual(count(plain.frame(7).crop(band), color), 0)
                self.assertEqual([(word[0], word[-1]) for word in plain.heading_words(7)], [("THE RIM", 1)])

    def test_follow_plays_a_video_in_a_callout(self):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=red:s=320x240:d=1:r=24", "-f", "lavfi",
                        "-i", "color=blue:s=320x240:d=2:r=24", "-filter_complex", "[0][1]concat=n=2",
                        "-pix_fmt", "yuv420p", self.root / "clip.mp4"], check=True)
        callout = {"title": "Go", "source": "clip.mp4", "start": .5, "mile": 5, "from": 2, "to": 6}
        rim = self.variant(FOLLOW, callouts=[callout])
        first, later, held = (rim.frame(t) for t in (2.42, 4, 5.6))

        self.assertGreater(count(first, (255, 0, 0)), 3000)
        self.assertGreater(count(later, BLUE), 3000)
        self.assertGreater(count(held, BLUE), 3000)

    def test_day_moves_in_until_the_route_is_left_of_the_callouts(self):
        day = self.variant(DAY)
        (_, first), (center, last) = day.camera(0), day.camera(4)
        left, right = ((x - center[0]) / last * 1920 + 960 for x in (1800, 3300))

        self.assertAlmostEqual(first, 3840)
        np.testing.assert_allclose((left, right), (160, 960), atol=2)

    def test_day_shows_everything_when_the_route_fills_the_frame(self):
        write_gpx(self.root / "wide.gpx", along(100, 3700))
        day = Ride(self.write("wide.json", {"map": DAY | {"stops": ["A", "B"]}}, days=["wide.gpx"]), 480).map("map")

        for seconds in (0, 2, 4):
            self.assertEqual((*day.camera(seconds)[0], day.camera(seconds)[1]), (1920, 1080, 3840))

    def test_day_draws_the_route_and_shows_callouts_at_their_time(self):
        day = self.variant(DAY)
        start, during, end = (day.frame(t) for t in (.5, 4, 8.8))

        self.assertGreater(count(end, drawing.ORANGE), count(start, drawing.ORANGE) + 100)
        self.assertEqual([count(image, BLUE) > 3000 for image in (start, during, end)], [False, True, False])

    def test_day_names_every_stop_so_far(self):
        words = self.variant(DAY).stop_words(lambda points: np.array([200., 100]), 5, cover=0)

        self.assertEqual([word[0] for word in words], ["FIRST", "SECOND", "THIRD"])

    def test_day_puts_the_name_of_the_finish_where_it_is_told(self):
        spots = {side: self.variant(DAY, finish_side=side).stop_words(lambda points: np.array([100., 100]), 5, 0)[-1][2]
                 for side in ("left", "above", "below")}

        self.assertLess(spots["left"][0], 380)
        self.assertLess(spots["above"][1], 400)
        self.assertGreater(spots["below"][1], 400)
        with self.assertRaisesRegex(MapError, "beside"):
            self.variant(DAY, finish_side="beside")

    def test_day_can_hold_back_names_until_it_has_moved_in(self):
        day = self.variant(DAY, names=["hill"], late_names=["hill"])

        self.assertEqual([round(day.names_shown(t)[0][1], 1) for t in (1, 4)], [0, .9])

    def test_day_needs_a_stop_for_each_end(self):
        with self.assertRaisesRegex(MapError, "3 stops"):
            self.variant(DAY, stops=["FIRST", "SECOND"])

    def test_miles_sets_the_length_of_today(self):
        ride = Ride(self.write("miles.json", miles=50), 480)

        self.assertAlmostEqual(ride.today.length, 50)
        np.testing.assert_allclose(ride.today.at(25), self.ride.today.at(self.ride.today.length / 2), atol=1)

    def test_trip_draws_every_day_and_its_picture(self):
        trip = self.ride.map("trip")
        early, late = trip.frame(3.8), trip.frame(8)

        self.assertGreater(count(late, drawing.ORANGE), count(early, drawing.ORANGE))
        self.assertGreater(count(late, BLUE), count(early, BLUE) * 1.8)

    def test_trip_needs_a_picture_for_each_day(self):
        with self.assertRaisesRegex(MapError, "2 pictures"):
            self.variant(TRIP, pictures=TRIP["pictures"][:1])

    def test_problems_in_the_settings_are_named(self):
        missing = {key: value for key, value in FOLLOW.items() if key != "dot"}
        for expected, base in (("dot", missing), ("spiral", FOLLOW | {"type": "spiral"}),
                               ("go up", FOLLOW | {"dot": [[2, 1], [1, 2]]}), ("valley", OVERVIEW | {"names": {"valley": 1}}),
                               ("gone.jpg", FOLLOW | {"callouts": [FOLLOW["callouts"][0] | {"source": "gone.jpg"}]})):
            with self.subTest(expected), self.assertRaisesRegex(MapError, expected):
                self.variant(base)
        with self.assertRaisesRegex(MapError, "rimm"):
            self.ride.map("rimm")

    def test_makes_stills_and_a_video(self):
        settings = self.write("short.json", {"rim": FOLLOW | {"seconds": .5}})
        with contextlib.redirect_stdout(io.StringIO()):
            stills = flat_map.main(["still", str(settings), "rim", "0,0.25", "--width", "320"])
            video = flat_map.main(["video", str(settings), "rim", str(self.root / "out.mp4"), "--width", "320"])

        self.assertEqual((stills, video), (0, 0))
        self.assertTrue((self.root / "stills" / "rim-00.25.jpg").is_file())
        self.assertTrue((self.root / "out.mp4").is_file())

    def test_lists_names_near_the_route(self):
        rows = ["feature_name|feature_class|prim_lat_dec|prim_long_dec"]
        for name, place in (("Near Hill", (2400, 950)), ("Far Hill", (2400, 100)), ("Outside", (5000, 1000))):
            lat, lon = FRAME.lat_lon(np.array(place))
            rows.append(f"{name}|Summit|{lat}|{lon}")
        (self.root / "names.txt").write_text("\n".join(rows))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = flat_map.main(["names", str(self.settings), str(self.root / "names.txt"), "--near", "1"])

        self.assertEqual(result, 0)
        self.assertIn("Near Hill", out.getvalue())
        self.assertNotIn("Far Hill", out.getvalue())
        self.assertNotIn("Outside", out.getvalue())

    def test_a_problem_is_explained_without_a_traceback(self):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            result = flat_map.main(["still", str(self.root / "missing.json"), "rim", "1"])

        self.assertEqual(result, 1)
        self.assertIn("missing.json", errors.getvalue())
