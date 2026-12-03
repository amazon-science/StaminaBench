"""Nomix: a line takes units from a single lot in each allocation, chosen by a rule."""

from ..feature import Feature


class Nomix(Feature):
    NAME = "nomix"

    def taking_lots(self, line, lots):
        offering = [(lot, k) for lot, k in ((lot, self.sim.offer(lot, line)) for lot in lots) if k > 0]
        if not offering:
            return []
        if self.params["mode"] == "WHOLE":
            whole = [lot for lot, k in offering if k >= line.need()]
            if whole:
                return whole[:1]
            if self.params["short"] == "MOST":
                return [max(offering, key=lambda entry: entry[1])[0]]  # the first of the largest offers
        return [offering[0][0]]
