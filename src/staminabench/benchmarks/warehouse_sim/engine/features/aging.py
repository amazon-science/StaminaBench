"""Aging: in the tally step, an open order of priority 2 or 3 whose aging count reaches `every` is promoted to a
priority 1 more urgent. The count grows in every tally step (AGE) or only while the order needs units (WAIT), and goes
back to 0 at a promotion, and also whenever a line of the order takes units (reset ALLOC)."""

from ..core_names import OPEN
from ..feature import Feature


class Aging(Feature):
    NAME = "aging"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {}  # order -> its aging count, 0 until it first grows

    def on_alloc(self, task):
        if self.params["reset"] == "ALLOC":
            self.count[task.order] = 0

    def on_step(self, step):
        if step != "TALLY":
            return
        for order in self.sim.orders:
            if order.state != OPEN or order.prio == 1:
                continue
            if self.params["clock"] == "WAIT" and order.need() == 0:
                continue
            self.count[order] = self.count.get(order, 0) + 1
            if self.count[order] == self.params["every"]:
                order.prio -= 1
                self.count[order] = 0
                self.sim.emit("PROMOTE", order.name, order.prio)

    def order_fields(self, order):
        return [order.prio]
