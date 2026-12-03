"""Largelot: the lot policy LARGE, which takes the lots of an item with the most free units first: their free units
when the line takes units, or at the start of the allocation step (a parameter); lots with equally many by number,
the smallest or the largest first (a parameter)."""

from ..feature import Feature


class Largelot(Feature):
    NAME = "largelot"
    LOT_POLICIES = ("LARGE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.start = None  # during an allocation step: lot -> its free units at the start of the step

    def before_step(self, step):
        if step == "ALLOCATION":
            self.start = {lot: lot.free() for lot in self.sim.lots}

    def on_step(self, step):
        if step == "ALLOCATION":
            self.start = None

    def size(self, lot):
        return self.start[lot] if self.params["when"] == "STEP" else lot.free()

    def lot_rank(self, lots, line):
        sign = 1 if self.params["ties"] == "OLDEST" else -1
        return sorted(lots, key=lambda lot: (-self.size(lot), sign * lot.number))
