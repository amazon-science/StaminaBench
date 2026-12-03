"""Wait statistics: report lines `WAITS <group> <count> <total> <mean> <largest> <order>` over the shipped orders (or
every placed order), by priority and for all of them (or for all of them only), where the wait of an order is its
report wait or the ticks from its placing to its finish (or to the end)."""

from ..core_names import SHIPPED
from ..feature import Feature


class Waitstats(Feature):
    NAME = "waitstats"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.placed = []  # orders whose PLACED event was written, in order number order

    def on_placed(self, order):
        self.placed.append(order)

    def wait(self, order):
        if self.params["wait"] == "REPORT":
            return order.wait
        end = self.sim.t if order.finish is None else order.finish
        return end - order.created

    def report(self):
        orders = self.placed
        if self.params["orders"] == "SHIPPED":
            orders = [o for o in orders if o.state == SHIPPED]
        groups = [(str(prio), [o for o in orders if o.prio == prio]) for prio in (1, 2, 3)]
        groups = (groups if self.params["group"] == "PRIO" else []) + [("ALL", orders)]
        lines = []
        for name, group in groups:
            if not group:
                lines.append(f"WAITS {name} 0 0 0 0 -")
                continue
            waits = [self.wait(o) for o in group]
            largest = max(waits)
            first = group[waits.index(largest)]
            lines.append(f"WAITS {name} {len(group)} {sum(waits)} {sum(waits) // len(group)} {largest} {first.name}")
        return lines
