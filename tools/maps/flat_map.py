# /// script
# requires-python = ">=3.12"
# dependencies = ["fitdecode", "numpy", "pillow", "rasterio"]
# ///
"""Draw animated maps of a ride over shaded ground.

usage: flat_map.py fetch SETTINGS
       flat_map.py names SETTINGS NAMES.txt [--near MILES]
       flat_map.py profile SETTINGS OUT.json
       flat_map.py still SETTINGS MAP 1,8,15 [--width N]
       flat_map.py video SETTINGS MAP OUT.mp4 [--width N]

SETTINGS is a JSON file kept with the ride. fetch downloads the ground into terrain/ beside it,
stills go into stills/, and frames of callout videos into callouts/.
"""
import argparse
import csv
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

import climb
import output
import relief
from day_map import Day
from ground import MapError
from relief import Frame, Relief
from route import Route, read_route
from tall_maps import TallFollow, TallOverview, TallTrip
from wide_maps import Follow, Overview, Trip

KINDS = {("overview", "wide"): Overview, ("follow", "wide"): Follow, ("trip", "wide"): Trip,
         ("day", "wide"): Day,
         ("overview", "tall"): TallOverview, ("follow", "tall"): TallFollow, ("trip", "tall"): TallTrip}
ROUTE_STEP = .008  # miles between the points of today's route
STRIP_STEP = .025  # miles between heights in the elevation strip


class Ride:
    """The routes, the ground and the names that every map of a ride shares."""

    def __init__(self, settings_path, width=None):
        self.path = Path(settings_path)
        self.settings = read_settings(self.path)
        self.width = width
        self.relief = Relief(self.path.parent / "terrain", self.settings.get("closeup"), self.settings.get("tall"))
        frame = self.relief.frame

        lines = [read_route(self.path.parent / name) for name in self.settings["days"]]
        days = [frame.units(lats, lons) for lats, lons, _ in lines]
        miles = lines[-1][2]
        if "miles" in self.settings:
            miles = miles * self.settings["miles"] / miles[-1]
        self.today = Route.spaced(days[-1], miles, ROUTE_STEP)
        self.earlier = Route.measured(np.vstack(days[:-1])) if days[1:] else None
        self.days = [Route.measured(day[::max(1, len(day) // 1500)]) for day in days]
        self.names = {key: name | {"place": frame.units(*([value] for value in name["at"]))[0]}
                      for key, name in self.settings.get("names", {}).items()}

        self.strip_miles = np.arange(0, self.today.length, STRIP_STEP)
        heights = self.relief.heights(np.array([self.today.at(mile) for mile in self.strip_miles]))
        self.strip = np.convolve(np.pad(heights, 7, mode="edge"), np.ones(15) / 15, "valid")

    def map(self, name):
        try:
            settings = self.settings["maps"][name]
        except KeyError:
            raise MapError(f"no map called {name}; there are {', '.join(self.settings['maps'])}") from None
        kind = settings.get("type"), settings.get("shape", "wide")
        if kind not in KINDS:
            raise MapError(f"{name}: there is no {kind[1]} {kind[0]} map")
        try:
            return KINDS[kind](self, settings)
        except KeyError as error:
            raise MapError(f"{name} has no {error} setting") from error

    def name(self, key):
        if key not in self.names:
            raise MapError(f"{key} is not in names")
        return self.names[key]

    def file(self, name):
        path = self.path.parent / name
        if not path.is_file():
            raise MapError(f"{path} not found")
        return path


def read_settings(path):
    try:
        settings = json.loads(path.read_text())
    except OSError as error:
        raise MapError(f"cannot read {path}: {error.strerror}") from error
    except json.JSONDecodeError as error:
        raise MapError(f"{path} is not JSON: {error}") from error
    for key in ("days", "maps"):
        if not settings.get(key):
            raise MapError(f"{path} has no {key!r} setting")
    return settings


def fetch(path):
    settings = read_settings(path)
    lines = [read_route(path.parent / name) for name in settings["days"]]
    frame = (Frame(settings["frame"]) if "frame" in settings else
             Frame.around(*(np.concatenate([line[axis] for line in lines]) for axis in (0, 1))))
    relief.fetch(path.parent / "terrain", frame, settings.get("closeup"), settings.get("tall"),
                 settings.get("colors"))


def list_names(ride, path, near):
    """Places in a USGS names file close to today's route, in the order the ride reaches them."""
    frame, today, found = ride.relief.frame, ride.today, []
    try:
        with open(path, encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file, delimiter="|"):
                lat, lon = float(row["prim_lat_dec"] or 0), float(row["prim_long_dec"] or 0)
                if not lat:
                    continue
                place = frame.units([lat], [lon])[0]
                away = np.hypot(*(today.points - place).T)
                miles = away.min() * frame.miles_per_unit()
                if miles <= near and (place >= 0).all() and (place <= relief.UNITS).all():
                    found.append((today.miles[away.argmin()], miles, row["feature_name"], row["feature_class"],
                                  lat, lon))
    except (OSError, KeyError) as error:
        raise MapError(f"{path} is not a USGS names file: {error}") from error
    for mile, miles, name, kind, lat, lon in sorted(found):
        print(f"mile {mile:5.1f}  {miles:4.1f} away  [{lat}, {lon}]  {name} ({kind})")


def start_worker(settings, name, width):
    global worker
    worker = Ride(settings, width).map(name)


def draw(seconds):
    return worker.frame(seconds)


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Draw animated maps of a ride.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, extras in (("fetch", ()), ("names", ("names",)), ("profile", ("out",)), ("still", ("map", "times")), ("video", ("map", "out"))):
        command = commands.add_parser(name)
        command.add_argument("settings", type=Path)
        for extra in extras:
            command.add_argument(extra)
        if name == "names":
            command.add_argument("--near", type=float, default=5, help="miles from the route")
        if name in ("still", "video"):
            command.add_argument("--width", type=int)
    options = parser.parse_args(arguments)

    try:
        if options.command == "fetch":
            fetch(options.settings)
            print("saved the ground")
            return 0
        if options.command == "names":
            list_names(Ride(options.settings), options.names, options.near)
            return 0
        if options.command == "profile":
            ride = Ride(options.settings)
            today = options.settings.parent / ride.settings["days"][-1]
            Path(options.out).write_text(json.dumps(climb.profile(today, ride.strip_miles, ride.strip)) + "\n")
            print(f"{options.out}: {ride.today.length:.1f} miles")
            return 0
        # Reads everything once here, so problems and callout videos are dealt with before the workers start.
        view = Ride(options.settings, options.width).map(options.map)
        with Pool(output.JOBS, start_worker, (options.settings, options.map, options.width)) as pool:
            if options.command == "still":
                output.save_stills(pool, draw, options.times, options.settings.parent / "stills", options.map)
            else:
                output.save_video(pool, draw, view.seconds, view.size, view.scale, options.out)
    except MapError as error:
        print(f"flat_map: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
