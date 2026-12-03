"""Fitlot: the lot policy FIT: a line takes its units from a single lot that can give its whole need (the one with
the fewest free units, or the first by number: a parameter); when no lot can, it takes from the lots with the most
free units first, or takes nothing (a parameter)."""

from ..feature import Feature


class Fitlot(Feature):
    NAME = "fitlot"
    LOT_POLICIES = ("FIT",)

    def fits(self, lot, line):
        return lot.free() >= line.need()

    def lot_rank(self, lots, line):
        fit = [lot for lot in lots if self.fits(lot, line)]
        rest = [lot for lot in lots if not self.fits(lot, line)]
        if self.params["choice"] == "BEST":
            fit.sort(key=lambda lot: (lot.free(), lot.number))
        else:
            fit.sort(key=lambda lot: lot.number)
        rest.sort(key=lambda lot: (-lot.free(), lot.number))
        return fit + rest

    def taking_lots(self, line, lots):
        if self.sim.lot_policy is not self:
            return lots
        fit = [lot for lot in lots if self.fits(lot, line)]
        if fit:
            return fit[:1]
        return lots if self.params["short"] == "SPLIT" else []
