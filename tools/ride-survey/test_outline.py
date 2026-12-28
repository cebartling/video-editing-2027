import copy
import json
import tempfile
import unittest
from pathlib import Path

import outline
from outline import Source
from ride import SurveyError

PLAN = {
    "title": "A ride", "idea": "Up, then down.",
    "parts": [
        {"name": "Title", "seconds": 20, "see": "The map draws itself"},
        {"name": "Up", "seconds": 60, "miles": [0, 5], "see": "The climb"},
        {"name": "Down", "seconds": 30, "miles": [5, 9], "see": "The descent"},
    ],
}


def plan(**changes):
    return copy.deepcopy(PLAN) | changes


def riding(name, mile, seconds, kind="gopro"):
    return Source(kind, name, [mile] * seconds)


class ReadTest(unittest.TestCase):
    def read(self, value):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "outline.json"
            path.write_text(json.dumps(value))
            return outline.read(path, 10)

    def refuses(self, words, value):
        with self.assertRaisesRegex(SurveyError, words):
            self.read(value)

    def test_reads_an_outline(self):
        self.assertEqual(self.read(PLAN), PLAN)

    def test_explains_what_is_wrong(self):
        self.refuses("idea is missing", plan(idea=""))
        self.refuses("parts is missing", plan(parts=[]))
        self.refuses("unknown setting: ideas", plan(ideas="x"))
        part = PLAN["parts"][1]
        self.refuses("Up: unknown setting: mile", plan(parts=[part | {"mile": 3}]))
        self.refuses("Up: seconds must be more than 0", plan(parts=[part | {"seconds": 0}]))
        self.refuses("Up: miles must be two numbers", plan(parts=[part | {"miles": [5, 2]}]))
        self.refuses("Up: the ride is only 10.0 miles", plan(parts=[part | {"miles": [5, 12]}]))
        self.refuses("Up: when must be before or after", plan(parts=[{"name": "Up", "seconds": 5, "when": "later"}]))
        self.refuses("Up: use miles or when, not both", plan(parts=[{**part, "when": "after"}]))
        self.refuses("part 1 has no name", plan(parts=[{"seconds": 3}]))

    def test_a_missing_file_says_what_to_do(self):
        with self.assertRaisesRegex(SurveyError, "write outline.json first"):
            outline.read(Path("/nowhere/outline.json"), 10)


class MaterialTest(unittest.TestCase):
    def test_lists_what_was_recorded_in_each_part(self):
        sources = [riding("G1", 2.0, 90), riding("G2", 7.0, 60), riding("D1", 3.0, 20, "drone"),
                   Source("photo", "P1", [4.9]), Source("photo", "P2", [5.0]), Source("kept", "m-0001", [2.0])]

        self.assertEqual(outline.material(PLAN["parts"][1], sources),
                         "1:30 riding, 0:20 drone, 2 photos, 1 liked clip")
        self.assertEqual(outline.material(PLAN["parts"][2], sources), "1:00 riding, 1 photo")

    def test_a_clip_that_crosses_into_the_next_part_counts_in_both(self):
        sources = [Source("gopro", "G1", [4.9] * 30 + [5.1] * 40)]

        self.assertEqual(outline.material(PLAN["parts"][1], sources), "0:30 riding")
        self.assertEqual(outline.material(PLAN["parts"][2], sources), "0:40 riding")

    def test_before_and_after_the_ride(self):
        part = {"name": "Evening", "seconds": 10, "when": "after"}
        sources = [Source("photo", "P1", ["after"]), Source("photo", "P2", ["before"]), Source("photo", "P3", [None])]

        self.assertEqual(outline.material(part, sources), "1 photo")

    def test_a_part_without_a_place_has_none(self):
        self.assertEqual(outline.material(PLAN["parts"][0], [riding("G1", 2.0, 90)]), "")


class CheckTest(unittest.TestCase):
    ENOUGH = [riding("G1", 2.0, 300), riding("G2", 7.0, 300)]

    def test_says_nothing_when_all_is_well(self):
        self.assertEqual(outline.check(PLAN, self.ENOUGH), [])

    def test_a_part_with_nothing_recorded_needs_a_map(self):
        self.assertEqual(outline.check(PLAN, [self.ENOUGH[0]]),
                         ["Nothing was recorded for **Down**, so it needs a map."])

    def test_photos_can_carry_a_part(self):
        photos = [Source("photo", f"P{n}", [6.0]) for n in range(8)]

        self.assertEqual(outline.check(PLAN, [self.ENOUGH[0], *photos]), [])
        self.assertEqual(outline.check(PLAN, [self.ENOUGH[0], *photos[:2]]), [
            "**Down** is 0:30 long, but there are only 0:00 of video and 2 photos. It needs a map, or less time."])

    def test_a_part_with_too_little_footage(self):
        found = outline.check(PLAN, [self.ENOUGH[0], riding("G2", 7.0, 12), Source("photo", "P1", [6.0])])
        self.assertEqual(found, ["**Down** is 0:30 long, but there are only 0:12 of video and 1 photo. "
                                 "It needs a map, or less time."])

    def test_a_part_with_a_map_needs_no_footage(self):
        parts = [PLAN["parts"][1], PLAN["parts"][2] | {"map": True}]
        self.assertEqual(outline.check(plan(parts=parts), [self.ENOUGH[0]]), [])

    def test_footage_that_no_part_covers(self):
        parts = [PLAN["parts"][1] | {"miles": [0, 3]}, PLAN["parts"][2] | {"miles": [6, 9]}]
        sources = [*self.ENOUGH, riding("G3", 4.0, 100), riding("G4", 5.0, 50), riding("G5", 9.5, 10)]

        self.assertEqual(outline.check(plan(parts=parts), sources),
                         ["No part covers miles 4.0 to 5.0, with 2:30 of video."])

    def test_liked_clips_and_suspected_crashes_that_no_part_covers(self):
        sources = [*self.ENOUGH, Source("kept", "m-0001", [9.5]), Source("kept", "m-0002", [9.6]),
                   Source("crash", "GX010001 at 1:05", [9.7])]

        self.assertEqual(outline.check(PLAN, sources), [
            "2 liked clips are in no part: m-0001 (mile 9.5), m-0002 (mile 9.6).",
            "A suspected crash is in no part: GX010001 at 1:05 (mile 9.7).",
        ])


class PageTest(unittest.TestCase):
    def test_shows_the_outline_with_what_there_is(self):
        page = outline.page(plan(said=["Best day ever"], questions=["Who is in orange?"]), [riding("G1", 2.0, 90)])

        self.assertIn("# A ride\n\nDraft, not approved yet.\n\nIdea: **Up, then down.** 1:50 in all.", page)
        self.assertIn("| 1 | Title | 0:20 |  | The map draws itself |  |", page)
        self.assertIn("| 2 | Up | 1:00 | 0-5 | The climb | 1:30 riding |", page)
        self.assertIn("## To check\n\n- Nothing was recorded for **Down**", page)
        self.assertIn('## In the creator\'s words\n\n- "Best day ever"', page)
        self.assertIn("## Questions\n\n- Who is in orange?", page)

    def test_an_approved_outline_says_when(self):
        page = outline.page(plan(approved="2026-12-28"), [riding("G1", 2.0, 300), riding("G2", 7.0, 300)])

        self.assertIn("Approved 2026-12-28.", page)
        self.assertNotIn("To check", page)


if __name__ == "__main__":
    unittest.main()
