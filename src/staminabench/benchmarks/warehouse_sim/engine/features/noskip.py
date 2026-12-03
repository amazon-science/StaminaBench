"""Noskip: in an allocation step, a line that is short of its item after the allocation of its order blocks that item
for the orders allocated after it (all of them, or those of a less urgent priority)."""

from ..feature import Feature


class Noskip(Feature):
    NAME = "noskip"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.blocked = {}  # item -> the most urgent priority of the orders that blocked it in this allocation step
        self.blocks = {}  # item -> its BLOCK events

    def before_step(self, step):
        if step == "ALLOCATION":
            self.blocked = {}

    def on_step(self, step):
        if step == "ALLOCATION":
            self.blocked = {}

    def usable(self, lot, line):
        prio = self.blocked.get(lot.item)
        if prio is None:
            return True
        return self.params["who"] == "LOWER" and line.order.prio <= prio

    def on_allocated(self, order):
        for line in order.lines:
            if line.need() == 0 or self.sim.available(line) >= line.need():
                continue
            if line.item in self.blocked:
                self.blocked[line.item] = min(self.blocked[line.item], order.prio)
                continue
            self.blocked[line.item] = order.prio
            self.blocks[line.item] = self.blocks.get(line.item, 0) + 1
            self.sim.emit("BLOCK", line.item, order.name)

    def item_fields(self, item):
        return [self.blocks.get(item, 0)]
