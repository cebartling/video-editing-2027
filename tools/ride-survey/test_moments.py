import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

import moments
from ride import SurveyError
from test_camera import clip


def footage(name="GX010001", seconds=700, hit=None):
    made = clip(name, seconds=float(seconds))
    made.start, made.peaks = 0.0, np.ones(seconds)
    if hit is not None:
        made.peaks[hit] = 12
    return made


def suggest(log, *clips, moving=None):
    return moments.suggest(log, [(made, moving or [True] * int(made.seconds)) for made in clips])


class SpreadTest(unittest.TestCase):
    def test_spreads_sixty_clips_evenly_over_the_riding_time(self):
        log = suggest([], footage("GX010001"), footage("GX010002", 1400))

        self.assertEqual(len(log), 60)
        self.assertEqual({moment["end"] - moment["start"] for moment in log}, {5})
        self.assertEqual(sum(moment["recording"] == "GX010001.MP4" for moment in log), 20)
        starts = [moment["start"] for moment in log if moment["recording"] == "GX010002.MP4"]
        self.assertTrue(all(30 <= gap <= 40 for gap in np.diff(starts)))

    def test_takes_only_riding_and_stays_inside_the_recording(self):
        moving = [False] * 100 + [True] * 100 + [False] * 100 + [True] * 100
        for moment in suggest([], footage(seconds=400), moving=moving):
            self.assertTrue(all(moving[int(moment["start"]):int(moment["end"])]))
            self.assertLess(moment["end"], 400)

    def test_picks_the_bumpiest_riding_in_the_middle_half_of_each_part(self):
        made = footage(seconds=306)  # 30 parts, with starts from 1 to 10, 11 to 20 and so on
        made.peaks[33:38] = 2
        made.peaks[61] = 3  # only reached from the edge of its part
        starts = [moment["start"] for moment in suggest([], made)]

        self.assertEqual(len(starts), 30)
        self.assertEqual(starts[3], 33)
        self.assertEqual(starts[6], 66)

    def test_bumps_never_make_clips_overlap(self):
        made = footage(seconds=306)
        made.peaks = np.random.default_rng(1).uniform(1, 3, 306)
        starts = [moment["start"] for moment in suggest([], made)]

        self.assertEqual(len(starts), 30)
        self.assertGreaterEqual(min(np.diff(starts)), 5)

    def test_a_short_ride_gets_fewer_and_they_never_overlap(self):
        starts = [moment["start"] for moment in suggest([], footage(seconds=60))]

        self.assertTrue(2 <= len(starts) <= 6)
        self.assertGreaterEqual(min(np.diff(starts)), 5)
        self.assertEqual(suggest([], footage(seconds=4)), [])


class RerunTest(unittest.TestCase):
    def setUp(self):
        self.clip = footage()
        self.log = suggest([], self.clip)

    def test_changes_nothing_when_nothing_was_rejected(self):
        self.log[3] |= {"status": "kept", "decided_by": "user", "title": "Rocks", "note": "Yes"}
        before = json.dumps(self.log)

        self.assertEqual(json.dumps(suggest(json.loads(before), self.clip)), before)

    def test_replaces_a_rejected_clip_with_another_from_the_same_part(self):
        self.log[3] |= {"status": "rejected", "decided_by": "agent"}
        again = suggest(self.log, self.clip)

        new = next(moment for moment in again if moment["id"] == "m-0061")
        self.assertEqual(len(again), 61)
        self.assertTrue(5 <= abs(new["start"] - self.log[3]["start"]) <= 12)
        for other in again:
            if other is not new:
                self.assertGreaterEqual(abs(new["start"] - other["start"]), 5)

    def test_stops_when_a_part_has_nothing_left(self):
        for _ in range(4):
            for moment in self.log:
                moment |= {"status": "rejected", "decided_by": "user"}
            self.log = suggest(self.log, self.clip)

        starts = sorted(moment["start"] for moment in self.log)
        self.assertGreaterEqual(min(np.diff(starts)), 5)

    def test_a_moment_the_user_added_counts(self):
        added = self.log.pop(3) | {"id": "mine", "source": "user"}

        self.assertEqual(len(suggest(self.log + [added], self.clip)), 60)


class CrashTest(unittest.TestCase):
    def test_suggests_every_hard_hit_with_what_led_to_it(self):
        moving = [True] * 104 + [False] * 596
        crash = next(moment for moment in suggest([], footage(hit=100), moving=moving) if moment["crash"])

        self.assertEqual((crash["start"], crash["end"]), (96, 106))
        self.assertRegex(crash["reason"], "12.0 g.*moving.*stopped soon after")

    def test_a_hit_outside_riding_time_is_still_suggested(self):
        log = suggest([], footage(hit=2), moving=[False] * 700)

        self.assertEqual([(moment["crash"], moment["start"]) for moment in log], [(True, 0)])
        self.assertIn("not moving", log[0]["reason"])

    def test_a_rejected_crash_is_not_suggested_again(self):
        log = suggest([], footage(hit=100))
        next(moment for moment in log if moment["crash"]).update(status="rejected", decided_by="user")

        self.assertEqual(sum(moment["crash"] for moment in suggest(log, footage(hit=100))), 1)


class LogTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "moments.json"

    def test_is_empty_at_first_and_comes_back_as_it_was_saved(self):
        self.assertEqual(moments.read(self.path), [])
        log = suggest([], footage())
        moments.save(self.path, log)
        self.assertEqual(moments.read(self.path), log)

    def test_says_what_is_wrong(self):
        good = suggest([], footage(hit=100))
        crash = next(number for number, moment in enumerate(good) if moment["crash"])
        for number, change, message in ((0, {"status": "maybe"}, "m-0001.*status"),
                                        (1, {"id": good[0]["id"]}, "twice"),
                                        (0, {"type": "rocks"}, "type"),
                                        (0, {"start": 9, "end": 9}, "end"),
                                        (crash, {"status": "rejected", "decided_by": "agent"}, "only the user")):
            log = json.loads(json.dumps(good))
            log[number] |= change
            moments.save(self.path, log)
            with self.subTest(message), self.assertRaisesRegex(SurveyError, message):
                moments.read(self.path)
        self.path.write_text("{")
        with self.assertRaisesRegex(SurveyError, "moments.json"):
            moments.read(self.path)


class ReviewTest(unittest.TestCase):
    def test_takes_the_answers_from_the_viewer(self):
        log = suggest([], footage())
        log[1]["note"] = "From the agent"
        moments.take_answers(log, {"shots": {
            log[0]["id"]: {"note": "", "opinions": {"clip": {"verdict": "like"}}},
            log[1]["id"]: {"note": "Hose", "opinions": {"clip": {"verdict": "dislike", "reason": "dull"}}},
            log[2]["id"]: {"note": "Longer", "opinions": {}},
            "gone": {"opinions": {"clip": {"verdict": "like"}}}}})

        self.assertEqual([(moment["status"], moment["decided_by"], moment["note"]) for moment in log[:4]],
                         [("kept", "user", None), ("rejected", "user", "dull: Hose"),
                          ("proposed", None, "Longer"), ("proposed", None, None)])

    def test_plans_a_review_with_crashes_first_and_without_rejected_clips(self):
        made = footage(hit=300)
        log = suggest([], made)
        spread = [moment for moment in log if not moment["crash"]]
        spread[0]["status"], spread[1]["status"] = "kept", "rejected"
        plan = moments.plan(log, {"GX010001.MP4": made}, lambda moment: "10:15  mi 3.2")

        shots = plan["shots"]
        self.assertEqual(len(shots), len(log) - 1)
        self.assertEqual([shots[0]["part"], shots[1]["part"], shots[-1]["part"]],
                         ["Suspected crashes", "To review", "Kept"])
        self.assertEqual((shots[0]["frames"], shots[1]["frames"]), (240, 120))
        self.assertEqual(shots[1]["clip"], {"id": "clip", "title": "10:15  mi 3.2  Riding", "kind": "gopro",
                                            "source": "GX010001.MP4", "start": spread[2]["start"]})


if __name__ == "__main__":
    unittest.main()
