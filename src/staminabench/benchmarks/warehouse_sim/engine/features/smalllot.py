"""Smalllot: the lot policy SMALL, which takes the lots of an item with the fewest units first: free units or units
on hand (a parameter), and lots with equally many by number, the smallest or the largest first (a parameter)."""

from ..feature import Feature


class Smalllot(Feature):
    NAME = "smalllot"
    LOT_POLICIES = ("SMALL",)

    def size(self, lot):
        return lot.free() if self.params["count"] == "FREE" else lot.qty

    def lot_rank(self, lots, line):
        sign = 1 if self.params["ties"] == "OLDEST" else -1
        return sorted(lots, key=lambda lot: (self.size(lot), sign * lot.number))
