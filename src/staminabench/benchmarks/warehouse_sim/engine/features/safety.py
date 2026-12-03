"""Safety: the lots of an item keep a reserve of `keep` units from the lines of orders of low priority."""

from ..feature import Feature


class Safety(Feature):
    NAME = "safety"

    def protected(self, line):
        """Whether the line's order is of a priority that may not take the reserve: 3 (P3), or 2 or 3 (P2)."""
        return line.order.prio >= int(self.params["protect"][1])

    def offer(self, lot, line, units):
        if not self.protected(line):
            return units
        lots = self.sim.usable_lots(line, lot.item)  # the reserve of the lot's item
        if self.params["split"] == "LAST":
            lots = lots[::-1]
        left = self.params["keep"]
        for other in lots:
            held = min(left, other.free())
            if other is lot:
                return min(units, other.free() - held)
            left -= held
        return units
