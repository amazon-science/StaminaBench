"""Lines: the allocation policy LINES, the orders by their line count, the fewest first (FEWEST) or the most first
(MOST), ties by need, the smallest first, then by number. The line count is the number of lines that need units
(NEEDED) or of all the lines of the order (ALL)."""

from ..feature import Feature


class Lines(Feature):
    NAME = "lines"
    POLICIES = ("LINES",)

    def count(self, order):
        if self.params["count"] == "ALL":
            return len(order.lines)
        return sum(1 for line in order.lines if line.need() > 0)

    def rank(self, orders):
        sign = 1 if self.params["first"] == "FEWEST" else -1
        return sorted(orders, key=lambda o: (sign * self.count(o), o.need(), o.number))
