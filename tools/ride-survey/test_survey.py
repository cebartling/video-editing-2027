import contextlib
import io
import json
import subprocess
import tempfile
import unittest
import unittest.mock
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

import sheets
import survey
from ride import SurveyError
from test_camera import second
from test_dji import flight
from test_ride import NORTH, write_fit

START = datetime(2024, 5, 1, 15, tzinfo=timezone.utc).timestamp()  # 9:00 in Denver
FIT_EPOCH = 631065600


class SurveyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.media = Path(folder.name)
        cls.video("GX010001.MP4", START + 60 + 30)
        cls.video("dji_0001.mp4", START + 600)
        cls.video("IMG_0001.MOV", START + 1200)
        cls.video("IMG_0002.MOV", START + 1300)
        cls.video("lost.mp4", None)
        cls.photo("IMG_0002.JPG", "2024:05:01 09:21:40", "-06:00")
        cls.photo("IMG_0003.JPG", "2024:05:01 10:59:00")
        cls.photo("undated.jpg", None)
        (cls.media / "GX010001.LRV").write_text("")
        rows = [(n, 38 + 5 * n * NORTH, -108, 5 * n, 1500 + n / 10, 5) for n in range(1800)]
        write_fit(cls.media / "ride.fit", rows, int(START) - FIT_EPOCH)

    @classmethod
    def video(cls, name, created):
        date = ["-metadata", f"creation_time={datetime.fromtimestamp(created, timezone.utc).isoformat()}"] \
            if created else []
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:r=24:d=5", "-pix_fmt",
                        "yuv420p", *date, str(cls.media / name)], check=True)

    @classmethod
    def photo(cls, name, taken, offset=None):
        exif = Image.Exif()
        if taken:
            exif.get_ifd(0x8769)[0x9003] = taken
        if offset:
            exif.get_ifd(0x8769)[0x9011] = offset
        Image.new("RGB", (300, 400), "green").save(cls.media / name, exif=exif)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "telemetry").mkdir()
        telemetry = b"".join(second(bump=4 if n == 2 else 0, place=START + 60 + n + .5) for n in range(5))
        (self.root / "telemetry/GX010001.gpmf").write_bytes(telemetry)

    def settings(self, **changes):
        path = self.root / "survey.json"
        path.write_text(json.dumps({"time_zone": "America/Denver", "media": [str(self.media)],
                                    "rides": [str(self.media / "ride.fit")]} | changes))
        return path

    def report(self, **changes):
        with contextlib.redirect_stdout(io.StringIO()):
            survey.measure(self.settings(**changes))
        return (self.root / "report.md").read_text()

    def line(self, report, name):
        return next(line for line in report.split("## The day")[1].splitlines() if name in line)

    def test_puts_every_source_on_one_timeline(self):
        report = self.report()

        for name, clock, mile in (("GX010001", "09:01:00", "0.2"), ("dji_0001", "09:10:00", "1.9"),
                                  ("IMG_0001", "09:20:00", "3.7"), ("IMG_0002", "09:21:40", "4.0")):
            self.assertRegex(self.line(report, name), rf"\| {clock} \| {mile} \|")
        self.assertRegex(self.line(report, "IMG_0003"), r"\| 10:59:00 \| +\|")
        self.assertNotRegex(self.line(report, "GX010001"), "None")
        self.assertIn("30.0 seconds fast", report)
        self.assertRegex(report, r"5\.0 g .*GX010001 at 0:02")

    def test_reports_what_it_could_not_place_and_what_it_left_out(self):
        report = self.report()

        self.assertRegex(report, "No time.*lost.*undated")
        self.assertRegex(report, "Live Photo.*1")
        self.assertRegex(report, "Not used.*GX010001.LRV")

    def test_says_where_nothing_was_recorded(self):
        rows = [(n, 38 + 5 * n * NORTH, -108, 5 * n, 1500, 5) for n in range(5400)]
        write_fit(self.root / "long.fit", rows, int(START) - FIT_EPOCH)

        self.assertIn("09:21 to 10:29", self.report(rides=["long.fit"]).split("Nothing recorded")[1])

    def test_fills_a_missing_stretch_from_a_planned_route(self):
        rows = [(n, 38 + 5 * n * NORTH, -108, 5 * n, 1500, 5) for n in range(300)]
        rows += [(n, 38 + 5 * n * NORTH, -108, 5 * (n - 900), 1500, 5) for n in range(1200, 1800)]
        write_fit(self.root / "part.fit", rows, int(START) - FIT_EPOCH)
        plan = f'<gpx><trk><trkpt lat="38" lon="-108"/><trkpt lat="{38 + 3000 * NORTH}" lon="-108"/>' \
               f'<trkpt lat="{38 + 9000 * NORTH}" lon="-108"/></trk></gpx>'
        (self.root / "plan.gpx").write_text(plan)
        hint = self.report(rides=["part.fit"])
        self.assertIn("fill_from", hint)
        self.assertRegex(self.line(hint, "dji_0001"), r"\| 09:10:00 \| +\|")

        report = self.report(rides=["part.fit"], fill_from="plan.gpx")
        self.assertRegex(report, "about 5.6 miles, .*2.8 of them filled in")
        self.assertRegex(self.line(report, "dji_0001"), r"\| 09:10:00 \| ~1.9 \|")
        self.assertRegex(self.line(report, "IMG_0002"), r"\| 09:21:40 \| 4.0 \|")
        self.assertIn("planned route", (self.root / "route.gpx").read_text())
        self.assertTrue((self.root / "joined.png").exists())

    def test_reads_where_a_photo_was_taken(self):
        exif = Image.Exif()
        exif.get_ifd(0x8825).update({1: "S", 2: (10.0, 30.0, 0.0), 3: "E", 4: (20.0, 0.0, 36.0)})
        Image.new("RGB", (30, 40)).save(self.root / "south.jpg", exif=exif)
        (self.root / "copies").mkdir()

        photo = survey.read_photo(self.root / "south.jpg", self.root / "copies", None)
        self.assertEqual([round(value, 5) for value in photo.place], [-10.5, 20.01])

    def test_never_prints_a_place(self):
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            survey.measure(self.settings())

        for text in (printed.getvalue(), (self.root / "report.md").read_text()):
            self.assertNotRegex(text, r"38\.\d|-108")

    def test_a_correction_in_the_settings_wins(self):
        self.assertRegex(self.line(self.report(camera_fast=90), "GX010001"), "09:00:00")

    def test_a_start_in_the_settings_wins_for_that_clip(self):
        report = self.report(camera_fast=90, clip_starts={"GX010001": "2024-05-01 09:05:00",
                                                          "dji_0001": "2024-05-01 09:15:00"})

        self.assertRegex(self.line(report, "GX010001"), "09:05:00")
        self.assertRegex(self.line(report, "dji_0001"), "09:15:00")
        self.assertRegex(self.line(report, "IMG_0001"), "09:20:00")
        self.assertIn("The start of 2 clips is from the settings", report)

    def test_a_clip_with_a_start_does_not_set_the_clock(self):
        self.assertNotIn("from the GPS", self.report(clip_starts={"GX010001": "2024-05-01 09:05:00"}))

    def test_corrects_the_clock_of_the_drone_and_the_phone(self):
        report = self.report(drone_fast=-60, phone_fast=100)

        self.assertRegex(self.line(report, "dji_0001"), "09:11:00")
        self.assertRegex(self.line(report, "IMG_0001"), "09:18:20")
        self.assertRegex(self.line(report, "IMG_0002"), "09:20:00")
        self.assertRegex(report, "drone's clock is 60.0 seconds slow, from the settings")
        self.assertRegex(report, "phone's clock is 100.0 seconds fast, from the settings")

    def test_measures_the_clock_of_a_drone_that_followed_the_rider(self):
        beside = [(38 + 5 * (600 + 20 + n / 3) * NORTH, -108) for n in range(15)]
        (self.root / "telemetry/dji_0001.djmd").write_bytes(flight(beside))
        report = self.report()

        self.assertRegex(report, "drone's clock is 20.0 seconds slow")
        self.assertRegex(self.line(report, "dji_0001"), "09:10:20")
        self.assertEqual(json.loads((self.root / "measurements.json").read_text())["drone_fast"], -20)

    def test_checks_every_drone_clip(self):
        (self.root / "telemetry/dji_0001.djmd").write_bytes(flight([(38, -108)] * 15))
        (self.media / "dji_0001.SRT").write_text("")
        self.addCleanup((self.media / "dji_0001.SRT").unlink)
        report = self.report()

        self.assertRegex(report.split("## Drone clips")[1],
                         r"\| dji_0001 \| 320x180 \| \d+ \| in the clip and \.SRT \| "
                         r"\*\*May be a compressed copy:\*\* smaller")
        self.assertNotRegex(report, "Not used.*dji_0001.SRT")

    def test_works_without_a_ride_file(self):
        self.assertRegex(self.line(self.report(rides=[]), "dji_0001"), "09:10:00")

    def test_keeps_the_measurements_for_other_tools(self):
        self.report()
        kept = json.loads((self.root / "measurements.json").read_text())

        gopro = next(clip for clip in kept["clips"] if clip["name"] == "GX010001")
        self.assertAlmostEqual(gopro["start"], START + 60, delta=.1)
        self.assertEqual(gopro["moving"], [True] * 5)
        self.assertEqual(kept["photos"][0]["name"], "IMG_0002")
        self.assertIn("<trkpt", (self.root / "route.gpx").read_text())

    def test_names_what_is_near(self):
        places = "feature_id|feature_name|feature_class" + "|x" * 14 + "\n" + \
            "|".join(["1", "High Pass", "Gap", *["x"] * 12, str(38 + 4500 * NORTH), "-108", "x"]) + "\n"
        (self.root / "names.txt").write_text(places, encoding="utf-8-sig")

        self.assertRegex(self.report(places=["names.txt"]), r"2\.[0-9].*High Pass \(Gap\)")

    def test_makes_labeled_sheets_and_keeps_its_frames(self):
        with contextlib.redirect_stdout(io.StringIO()):
            survey.make_sheets(self.settings(), 2)
            frames = {path: path.stat().st_mtime_ns for path in (self.root / "frames").glob("*.jpg")}
            survey.make_sheets(self.settings(), 2)

        self.assertEqual(len([path for path in frames if path.name.startswith("GX010001")]), 2)
        self.assertEqual(frames, {path: path.stat().st_mtime_ns for path in frames})
        self.assertEqual(sorted(path.name for path in (self.root / "sheets").glob("*.jpg")),
                         ["drone-1.jpg", "gopro-1.jpg", "phone-1.jpg", "photos-1.jpg"])

    def test_previews_the_moments_that_were_asked_for(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            survey.preview_clips(self.settings(), ["10001:1", "dji_0001:0:03.5"])

        self.assertIn("clips: 2 on 1 sheets", out.getvalue())
        with Image.open(self.root / "sheets/clips-1.jpg") as sheet:
            self.assertEqual(sheet.size, (2700, 199))
        self.assertEqual(sorted(path.name for path in (self.root / "frames").glob("*.jpg")),
                         ["GX010001-0001.jpg", "GX010001-03.5.jpg", "dji_0001-03.5.jpg"])

    def test_a_frame_that_two_previews_share_is_made_once(self):
        clip, made = survey.find_clip(survey.survey(self.settings()), "GX010001"), []
        with unittest.mock.patch.object(sheets, "grab", lambda clip, second, folder: made.append(second) or second):
            frames = sheets.grab_all([(clip, 1), (clip, 3.5), (clip, 3.5)], self.root / "frames")

        self.assertEqual((frames, sorted(made)), ([1, 3.5, 3.5], [1, 3.5]))

    def test_labels_a_preview_with_its_speed(self):
        day = survey.survey(self.settings())
        clip = survey.find_clip(day, "GX010001")

        self.assertEqual(survey.clip_label(day, clip, 2), "GX010001  0:02  09:01  mi 0.2  11 mph")

    def test_a_preview_has_no_speed_without_a_ride(self):
        day = survey.survey(self.settings(rides=[]))

        self.assertNotIn("mph", survey.clip_label(day, survey.find_clip(day, "GX010001"), 2))

    def test_says_which_moment_is_wrong(self):
        for moment, message in (("GX010001", "GX010001 is not a moment"), ("999:3", "no clip is called 999"),
                                ("0001:3", "0001 could be GX010001, dji_0001, IMG_0001"),
                                ("GX010001:9", "GX010001 lasts only 5 seconds")):
            with self.subTest(moment), self.assertRaisesRegex(SurveyError, message):
                survey.preview_clips(self.settings(), [moment])

    def test_suggests_moments_and_takes_the_answers_back(self):
        media = self.root / "ride"
        media.mkdir()
        date = datetime.fromtimestamp(START + 60, timezone.utc).isoformat()
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:r=24:d=30", "-pix_fmt",
                        "yuv420p", "-metadata", f"creation_time={date}", str(media / "GX010009.MP4")], check=True)
        settings = self.settings(media=["ride"], camera_fast=0)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            survey.suggest_moments(settings)
        log = json.loads((self.root / "moments.json").read_text())["moments"]
        plan = json.loads((self.root / "moments-plan.json").read_text())
        self.assertGreaterEqual(len(log), 2)
        self.assertRegex(plan["shots"][0]["clip"]["title"], r"09:01  mi 0\.\d  Riding")
        self.assertTrue((self.root / "sheets/moments-1.jpg").exists())
        self.assertIn(f"{len(log)} to review", out.getvalue())

        for moment in log:
            moment["checked"] = True
        (self.root / "moments.json").write_text(json.dumps({"moments": log}))
        (self.root / "moments").mkdir()
        (self.root / "moments/review.json").write_text(json.dumps(
            {"shots": {log[0]["id"]: {"note": "", "opinions": {"clip": {"verdict": "like"}}}}}))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            survey.suggest_moments(settings)
        self.assertEqual(json.loads((self.root / "moments.json").read_text())["moments"][0]["status"], "kept")
        self.assertIn("1 kept", out.getvalue())
        self.assertFalse((self.root / "sheets/moments-1.jpg").exists())

    def test_checks_an_outline_against_the_day(self):
        settings = self.settings()
        (self.root / "outline.json").write_text(json.dumps({"title": "A ride", "idea": "Up.", "parts": [
            {"name": "All of it", "seconds": 5, "miles": [0, 5]},
            {"name": "Later", "seconds": 5, "when": "after", "map": True}]}))
        with contextlib.redirect_stdout(io.StringIO()):
            survey.suggest_moments(settings)
            log = json.loads((self.root / "moments.json").read_text())
            for moment in log["moments"]:
                moment |= {"status": "kept", "decided_by": "user"}
            (self.root / "moments.json").write_text(json.dumps(log))
            survey.check_outline(settings)
        page = (self.root / "outline.md").read_text()

        self.assertIn("| 1 | All of it | 0:05 | 0-5 |  | 0:05 riding, 0:05 drone, 0:05 phone, 1 photo, 1 liked clip", page)
        self.assertRegex(page, r"\| 2 \| Later \| 0:05 \| after the ride \|  \| 1 photo, map \|")

    def test_an_outline_needs_a_ride(self):
        with self.assertRaisesRegex(SurveyError, "outline needs a ride file"):
            survey.check_outline(self.settings(rides=[]))

    def test_moments_need_a_ride(self):
        with self.assertRaisesRegex(SurveyError, "needs a ride file"):
            survey.suggest_moments(self.settings(rides=[]))

    def test_says_what_is_wrong(self):
        for change, message in (
            ({"media": ["gone"]}, "gone is not a folder"),
            ({"time_zone": "Mars/Base"}, "Mars/Base is not a time zone"),
            ({"time_zone": None}, "time_zone is missing"),
            ({"medias": []}, "unknown setting: medias"),
            ({"rides": ["gone.fit"]}, "gone.fit"),
            ({"clip_starts": {"GX019999": "2024-05-01 09:05:00"}}, "clip_starts: no clip is called GX019999"),
            ({"clip_starts": {"GX010001": "nine"}}, "clip_starts: nine is not a date and time"),
        ):
            with self.subTest(message), self.assertRaisesRegex(SurveyError, message):
                survey.measure(self.settings(**change))


if __name__ == "__main__":
    unittest.main()
