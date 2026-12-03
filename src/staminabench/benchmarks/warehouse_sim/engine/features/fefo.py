"""Fefo: the lot policy FEFO, which takes lots by their expiry ticks, the soonest first, and short-dated lots, which
offer units only to the orders of some priorities."""

from ..feature import Feature


class Fefo(Feature):
    NAME = "fefo"
    LOT_POLICIES = ("FEFO",)

    def expires(self, lot):
        """The tick at which `lot` expires, or None when it never expires."""
        return self.sim.feature("expiry").exp.get(lot)

    def lot_rank(self, lots, line):
        def key(lot):
            exp = self.expires(lot)
            return (exp is None, exp or 0, lot.number)
        return sorted(lots, key=key)

    def usable(self, lot, line):
        exp = self.expires(lot)
        if exp is None or exp > self.sim.t + self.params["margin"]:
            return True
        low = line.order.prio == 3
        return low if self.params["short"] == "LOW" else not low
