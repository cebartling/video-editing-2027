"""The outline: the story of the video in parts, checked against what was recorded."""
import json
from dataclasses import dataclass

from ride import SurveyError

KEYS = {"title", "idea", "approved", "parts", "said", "questions"}
PART_KEYS = {"name", "seconds", "miles", "when", "map", "see"}
VIDEO = {"gopro": "riding", "drone": "drone", "phone": "phone"}
PHOTO = 4  # seconds a photo is usually shown
WORTH_USING = 30  # seconds of video outside every part before it is mentioned


@dataclass
class Source:
    """A clip with the mile of each usable second, or a photo or moment with one. A mile can be before or after."""
    kind: str  # gopro, drone, phone, photo, kept or crash
    name: str
    spots: list


def read(path, miles):
    """The outline, for a ride of this many miles."""
    try:
        plan = json.loads(path.read_text())
    except FileNotFoundError as error:
        raise SurveyError(f"write {path.name} first, beside the settings; the README shows how") from error
    except (OSError, json.JSONDecodeError) as error:
        raise SurveyError(f"cannot read {path}: {error}") from error
    if unknown := set(plan) - KEYS:
        raise SurveyError(f"unknown setting: {', '.join(sorted(unknown))}")
    for key in ("title", "idea", "parts"):
        if not plan.get(key):
            raise SurveyError(f"{key} is missing")
    for number, part in enumerate(plan["parts"], 1):
        if not part.get("name"):
            raise SurveyError(f"part {number} has no name")
        if problem := wrong_with(part, miles):
            raise SurveyError(f"{part['name']}: {problem}")
    return plan


def wrong_with(part, miles):
    if unknown := set(part) - PART_KEYS:
        return f"unknown setting: {', '.join(sorted(unknown))}"
    if not part.get("seconds", 0) > 0:
        return "seconds must be more than 0"
    if "miles" in part and "when" in part:
        return "use miles or when, not both"
    if part.get("when", "after") not in ("before", "after"):
        return "when must be before or after"
    if "miles" in part:
        if len(part["miles"]) != 2 or not 0 <= part["miles"][0] < part["miles"][1]:
            return "miles must be two numbers, the lower one first"
        if part["miles"][1] > round(miles, 1) + .1:
            return f"the ride is only {miles:.1f} miles"
    return None


def covers(part, spot):
    """Whether something recorded there could be in this part. A mile on the edge belongs to both parts."""
    if spot is None:
        return False
    if isinstance(spot, str):
        return part.get("when") == spot
    return "miles" in part and part["miles"][0] <= round(spot, 1) <= part["miles"][1]


def amount(part, sources, kind):
    """Seconds of video, or how many photos or moments."""
    return sum(covers(part, spot) for source in sources if source.kind == kind for spot in source.spots)


def material(part, sources):
    """What there is to work with, in words."""
    found = [f"{clock(seconds)} {name}" for kind, name in VIDEO.items() if (seconds := amount(part, sources, kind))]
    for kind, name in (("photo", "photo"), ("kept", "liked clip")):
        if number := amount(part, sources, kind):
            found.append(count(number, name))
    return ", ".join(found + ["map"] * bool(part.get("map")))


def check(plan, sources):
    """What to settle before anyone approves the outline."""
    found = []
    for part in plan["parts"]:
        if part.get("map") or not {"miles", "when"} & set(part):
            continue
        video, photos = sum(amount(part, sources, kind) for kind in VIDEO), amount(part, sources, "photo")
        if not video and not photos:
            found.append(f"Nothing was recorded for **{part['name']}**, so it needs a map.")
        elif video + PHOTO * photos < part["seconds"]:
            found.append(f"**{part['name']}** is {clock(part['seconds'])} long, but there are only {clock(video)} of "
                         f"video and {count(photos, 'photo')}. It needs a map, or less time.")
    return found + left_out(plan["parts"], sources)


def left_out(parts, sources):
    """Riding, liked clips and suspected crashes from miles that are in no part."""
    def outside(kinds):
        return sorted((spot, source.name) for source in sources if source.kind in kinds for spot in source.spots
                      if isinstance(spot, (int, float)) and not any(covers(part, spot) for part in parts))

    found, stretches = [], []
    edges = sorted(part["miles"][0] for part in parts if "miles" in part)
    for spot, _ in outside(VIDEO):
        # Two seconds are in the same stretch if no part starts between them.
        if stretches and not any(stretches[-1][-1] < edge <= spot for edge in edges):
            stretches[-1].append(spot)
        else:
            stretches.append([spot])
    for stretch in stretches:
        if len(stretch) >= WORTH_USING:
            found.append(f"No part covers miles {stretch[0]:.1f} to {stretch[-1]:.1f}, "
                         f"with {clock(len(stretch))} of video.")
    for kind, one, many in (("kept", "A liked clip is", "liked clips are"),
                            ("crash", "A suspected crash is", "suspected crashes are")):
        if lost := outside([kind]):
            names = ", ".join(f"{name} (mile {spot:.1f})" for spot, name in lost)
            found.append(f"{one if len(lost) == 1 else f'{len(lost)} {many}'} in no part: {names}.")
    return found


def page(plan, sources):
    """The outline as Markdown, to read and approve."""
    rows = [[number, part["name"], clock(part["seconds"]), place(part), part.get("see", ""), material(part, sources)]
            for number, part in enumerate(plan["parts"], 1)]
    titles = ["#", "Part", "Length", "Miles", "What we see", "What there is"]
    approved = f"Approved {plan['approved']}." if plan.get("approved") else "Draft, not approved yet."
    total = clock(sum(part["seconds"] for part in plan["parts"]))
    parts = [f"# {plan['title']}", approved, f"Idea: **{plan['idea']}** {total} in all.",
             "\n".join("| " + " | ".join(map(str, row)) + " |" for row in [titles, ["---"] * len(titles), *rows])]
    for title, lines in (("To check", check(plan, sources)),
                         ("In the creator's words", [f'"{words}"' for words in plan.get("said", [])]),
                         ("Questions", plan.get("questions", []))):
        if lines:
            parts += [f"## {title}", "\n".join(f"- {line}" for line in lines)]
    return "\n\n".join(parts) + "\n"


def place(part):
    if "when" in part:
        return f"{part['when']} the ride"
    return "-".join(f"{mile:g}" for mile in part.get("miles", []))


def clock(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def count(number, name):
    return f"{number or 'no'} {name}{'' if number == 1 else 's'}"
