"""Fill rates: report lines `FILL <group> <filled> <total> <rate>` for all the orders that count and per priority at
the end, where the orders that count are the placed ones (or those that terminated), and filled and total count units,
lines or orders."""

from ..core_names import TERMINATED
from ..feature import Feature


class Fillrate(Feature):
    NAME = "fillrate"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.placed = []  # orders with a PLACED event, in order number order

    def on_placed(self, order):
        self.placed.append(order)

    def counts(self, orders):
        """(filled, total) of `orders`."""
        measure = self.params["measure"]
        if measure == "UNITS":
            return sum(o.shipped() for o in orders), sum(o.units() for o in orders)
        if measure == "LINES":
            lines = [line for o in orders for line in o.lines]
            return sum(line.shipped == line.qty for line in lines), len(lines)
        return sum(o.shipped() == o.units() for o in orders), len(orders)

    def report(self):
        orders = self.placed
        if self.params["scope"] == "ENDED":
            orders = [o for o in orders if o.state in TERMINATED]
        groups = [("ALL", orders)] + [(str(prio), [o for o in orders if o.prio == prio]) for prio in (1, 2, 3)]
        lines = []
        for name, group in groups:
            filled, total = self.counts(group)
            lines.append(f"FILL {name} {filled} {total} {'-' if total == 0 else filled * 100 // total}")
        return lines
