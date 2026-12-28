"""One day of a trip: from the whole tour so far, in to today's route, with callouts and the name of every stop."""
import numpy as np

from drawing import GOLD, HEADING, LABEL, ORANGE, WHITE, YELLOW, clamp, ease
from ground import MapError
from relief import UNITS
from wide_maps import CREDIT, CalloutStyle, Moving


class Day(Moving):
    ZOOM = 3.2  # seconds to move in
    # Today's route ends up around this middle, within this width and height: below the title, left of the callouts.
    MIDDLE, ROOM = (560, 630), (800, 620)
    ROUTE, EARLIER, REST = (8, 5.4), 4, 3.2  # line widths
    CALLOUT = CalloutStyle(center=(1480, 480), largest=(690, 470), edge=9, margin=48, padding=16, text=27, fade=.35,
                           line=(3, 200), joins="left", shadow=(6, 10, 12, 150))
    LATE = 1.8  # when late names appear
    # Where the finish is named: right and down from it, and the anchor.
    SIDES = {"left": (-24, -4, "rm"), "above": (-12, -20, "lb"), "below": (-12, 20, "lt")}

    def __init__(self, ride, settings):
        super().__init__(ride, settings)
        self.title, self.subtitle, self.stops = (settings[key] for key in ("title", "subtitle", "stops"))
        if len(self.stops) != len(ride.days) + 1:
            raise MapError(f"{len(ride.days)} days need {len(ride.days) + 1} stops")
        side = settings.get("finish_side", "left")
        if side not in self.SIDES:
            raise MapError(f"finish_side is {side}; it can be {', '.join(self.SIDES)}")
        self.finish_spot = self.SIDES[side]
        self.names = [(ride.name(key), key in settings.get("late_names", []))
                      for key in settings.get("names", ride.names)]
        self.first, self.last = self._views()

    def _views(self):
        """The middle and width of the first and last views."""
        whole = np.array(UNITS) / 2, UNITS[0]
        low, high = self.ride.today.points.min(axis=0), self.ride.today.points.max(axis=0)
        across, down = self.SIZE
        width = max((high - low) / self.ROOM) * across
        if width >= UNITS[0]:
            return whole, whole
        middle = (low + high) / 2 + (np.array([across, down]) / 2 - self.MIDDLE) * width / across
        return whole, (middle, width)

    def camera(self, seconds):
        """The middle moves in step with the width, so the view closes in on one spot."""
        (start, widest), (end, narrowest) = self.first, self.last
        if narrowest == widest:
            return self.first
        closer = ease(seconds / self.ZOOM)
        width = np.exp(np.log(widest) * (1 - closer) + np.log(narrowest) * closer)
        part = (widest - width) / (widest - narrowest)
        return start * (1 - part) + end * part, width

    def frame(self, seconds):
        days, today = self.ride.days, self.ride.today
        image, place = self.view(*self.camera(seconds))
        mile = self.mile(seconds)
        cover = self.cover(seconds)

        layer = self.layer()
        names = [(name, shown) for name, shown in self.names_shown(seconds)
                 if not self._under_title(place(name["place"]) / self.scale)]
        words = self.tags(layer, place, names, cover, heading=1)
        self.draw_ahead(image, place, mile, .5, .40)
        if mile > .02:
            self.route(layer, place(today.piece(0, mile)), *self.ROUTE)
        for day in days:
            self.dot(layer, place(day.at(0)), 9 if day is days[-1] else 6, WHITE)
        self.dot(layer, place(today.at(today.length)), 11, GOLD)
        self.mark_callouts(layer, place, seconds)
        if mile < today.length - .05:
            self.dot(layer, place(today.at(mile)), self.DOTS["moving"], ORANGE, WHITE)
        image.alpha_composite(layer.reduce(2))

        shown = ease((seconds - .6) / .7)
        words += self.stop_words(place, seconds, cover)
        words += [(self.title, HEADING, (70, 60, 100, "la"), WHITE, shown),
                  (self.subtitle, LABEL, (70, 160, 34, "la"), WHITE, shown),
                  (f"Mile {mile:.1f}", LABEL, (70, 1030, 36, "ls"), WHITE, shown),
                  (CREDIT, LABEL, (1895, 1066, 15, "rd"), (225, 225, 225), .75 * shown)]
        self.write(image, words)
        self.draw_callouts(image, place, seconds)
        return image.convert("RGB")

    def names_shown(self, seconds):
        return [(name, .9 * (ease((seconds - self.LATE) / 1) if late else 1)) for name, late in self.names]

    @staticmethod
    def _under_title(point):
        return point[0] < 1000 and point[1] < 230

    def stop_words(self, place, seconds, cover):
        """The start of each day, then today's finish. Those before today appear while moving in, and stay smaller."""
        days, words = self.ride.days, []
        spots = [day.at(0) for day in days] + [self.ride.today.at(self.ride.today.length)]
        for index, (text, spot) in enumerate(zip(self.stops, spots)):
            x, y = place(spot) / self.scale
            shown = (clamp((x - 60) / 60) * clamp((1780 - x) / 60) * clamp((y - 215) / 30) * clamp((1050 - y) / 30)
                     * (1 - cover if x > 900 else 1))
            (across, down, anchor), size, color = (24, 4, "lm"), 28, WHITE
            if index == len(days):
                (across, down, anchor), size, color = self.finish_spot, 34, YELLOW
            elif index < len(days) - 1:
                size, shown = 22, shown * .75 * ease(seconds / self.ZOOM)
            words.append((text, LABEL, (x + across, y + down, size, anchor), color, shown))
        return words
