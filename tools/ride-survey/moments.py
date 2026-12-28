"""The moment log: bumpy clips spread over the riding time, every suspected crash, and what was decided about them."""
import json
from itertools import takewhile

import numpy as np

import camera
from ride import SurveyError

CLIPS = 60
LENGTH = 5  # seconds
LEAST_RIDING = 10  # seconds for each clip, so a short ride gets fewer
EDGE = 1  # second left free at each end of a recording, for dissolves
HARD_HIT = 4  # g; the one known crash was 12, and handling the bike has reached 5
MOST_HITS = 50
BEFORE, AFTER = 4, 6  # seconds around a hit
FRAMES_PER_SECOND = 24  # near enough for a review
STATUSES, TYPES = ("proposed", "kept", "rejected"), ("action", "scenery", "people", "story")


def read(path):
    """The moments in the log, or none if there is no log yet."""
    if not path.exists():
        return []
    try:
        log = json.loads(path.read_text())["moments"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as error:
        raise SurveyError(f"cannot read {path}: {error!r}") from error
    seen = set()
    for moment in log:
        name = moment.get("id")
        if name in seen:
            raise SurveyError(f"{name} is in {path.name} twice")
        seen.add(name)
        if moment["status"] not in STATUSES:
            raise SurveyError(f"{name}: status must be one of {', '.join(STATUSES)}")
        if moment["type"] not in TYPES:
            raise SurveyError(f"{name}: type must be one of {', '.join(TYPES)}")
        if moment["end"] <= moment["start"]:
            raise SurveyError(f"{name}: end must be after start")
        if moment["crash"] and moment["status"] == "rejected" and moment["decided_by"] != "user":
            raise SurveyError(f"{name}: only the user can reject a suspected crash")
    return log


def save(path, log):
    """Replace the log in one step, so a failure never loses what was decided."""
    unfinished = path.with_suffix(".partial")
    unfinished.write_text(json.dumps({"moments": log}, indent=2) + "\n")
    unfinished.replace(path)


def suggest(log, rides):
    """The log with new suggestions. rides pairs each clip, in order of time, with whether each second is riding."""
    log = list(log)
    for clip, moving in rides:
        for hit in takewhile(lambda hit: hit.force >= HARD_HIT, camera.impacts([clip], MOST_HITS)):
            if not any(moment["crash"] and inside(moment, clip, hit.second) for moment in log):
                add(log, clip, max(0, hit.second - BEFORE), min(int(clip.seconds), hit.second + AFTER),
                    "Suspected crash", describe(hit, moving), crash=True)
    for part in parts(rides):
        spots = {(clip.path.name, second) for clip, second in part}
        here = [moment for moment in log if not moment["crash"]
                and (moment["recording"], int(moment["start"])) in spots]
        if any(moment["status"] != "rejected" for moment in here):
            continue
        free = [spot for spot in part if not any(overlaps(moment, *spot) for moment in log)]
        if free:
            middle, edge = part[len(part) // 2], len(part) // 4
            if not here:  # staying off the edges keeps clips from neighboring parts well apart
                inner = {(clip.path.name, second) for clip, second in part[edge:len(part) - edge]}
                free = [spot for spot in free if (spot[0].path.name, spot[1]) in inner] or free
            clip, second = min(free, key=lambda spot: (-from_rejected(here, *spot), -bumpiness(*spot),
                                                       spot[0] is not middle[0], abs(spot[1] - middle[1])))
            add(log, clip, second, second + LENGTH, "Riding", "Riding time")
    return log


def parts(rides):
    """The places a clip could start, in equal parts of the riding time."""
    spots = [(clip, second) for clip, moving in rides
             for second in range(EDGE, min(len(moving), int(clip.seconds) - EDGE) - LENGTH + 1)
             if all(moving[second:second + LENGTH])]
    count = min(CLIPS, -(-len(spots) // LEAST_RIDING))
    edges = np.linspace(0, len(spots), count + 1).round().astype(int)
    return [spots[first:last] for first, last in zip(edges, edges[1:])]


def inside(moment, clip, second):
    return moment["recording"] == clip.path.name and moment["start"] <= second < moment["end"]


def overlaps(moment, clip, second):
    return moment["recording"] == clip.path.name and moment["start"] < second + LENGTH and second < moment["end"]


def from_rejected(rejected, clip, second):
    """Seconds to the nearest rejected clip, because what was wrong there may still be in the picture."""
    return min((abs(moment["start"] - second) for moment in rejected if moment["recording"] == clip.path.name),
               default=0)


def bumpiness(clip, second):
    """The hardest hits in a clip's seconds, added up, because the best parts of a ride are often rocky."""
    return clip.peaks[second:second + LENGTH].sum()


def describe(hit, moving):
    text = f"A hit of {hit.force:.1f} g"
    if not moving:
        return text
    before, after = moving[max(0, hit.second - 3):hit.second + 1], moving[hit.second + 5:hit.second + 10]
    if not any(before):
        return text + " while not moving, so probably someone handling the bike"
    return text + " while moving" + (", and the bike stopped soon after" if after and not any(after) else "")


def add(log, clip, start, end, title, reason, crash=False):
    number = max((int(moment["id"][2:]) for moment in log if moment["id"].startswith("m-")), default=0) + 1
    log.append({"id": f"m-{number:04d}", "camera": clip.kind, "recording": clip.path.name, "start": start, "end": end,
                "type": "action", "title": title, "reason": reason, "crash": crash, "source": "tool",
                "checked": False, "status": "proposed", "decided_by": None, "note": None})


def take_answers(log, review):
    """Put the likes, dislikes and notes from the storyboard viewer in the log."""
    for moment in log:
        answer = review.get("shots", {}).get(moment["id"])
        if not answer:
            continue
        opinion, note = answer.get("opinions", {}).get("clip"), answer.get("note")
        if opinion:
            moment |= {"status": "kept" if opinion["verdict"] == "like" else "rejected", "decided_by": "user"}
            note = ": ".join(filter(None, [opinion.get("reason"), note]))
        if note:
            moment["note"] = note


def plan(log, clips, where):
    """A storyboard of the moments that are not rejected. clips are by file name; where says when and where."""
    order = {name: number for number, name in enumerate(clips)}
    shots = []
    for moment in sorted(log, key=lambda moment: (order[moment["recording"]], moment["start"])):
        if moment["status"] != "rejected":
            part = "Suspected crashes" if moment["crash"] else "Kept" if moment["status"] == "kept" else "To review"
            shots.append({"id": moment["id"], "part": part, "why": moment["reason"], "caption": "",
                          "frames": round((moment["end"] - moment["start"]) * FRAMES_PER_SECOND),
                          "clip": {"id": "clip", "title": f"{where(moment)}  {moment['title']}".strip(),
                                   "kind": moment["camera"], "source": str(clips[moment["recording"]].path),
                                   "start": moment["start"]}})
    first = ("Suspected crashes", "To review", "Kept")
    return {"title": "Suggested moments", "shots": sorted(shots, key=lambda shot: first.index(shot["part"]))}
