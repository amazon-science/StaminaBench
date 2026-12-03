"""Shortship: a line that has needed units in `limit` tally steps in a row is shorted in the tally step: its needed
units are cut from its units ordered. With lines STARTED, only a line that has taken units counts; with urgent
KEEP, the lines of orders of priority 1 are never shorted. An order whose units all become cut closes;
one whose units are then all shipped enters SHIPPED."""

from ..core_names import CLOSED, OPEN, SHIPPED
from ..feature import Feature


class Shortship(Feature):
    NAME = "shortship"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {}  # line -> its short count
        self.cut = {}  # order -> its units that were cut

    def due(self, line):
        """Whether `line` is shorted in this tally step, after its count changes."""
        if line.need() == 0 or (line.need() == line.qty and self.params["lines"] == "STARTED"):
            self.count[line] = 0
            return False
        self.count[line] = self.count.get(line, 0) + 1
        if self.count[line] < self.params["limit"]:
            return False
        self.count[line] = 0
        return True

    def short(self, line):
        units = line.need()
        line.qty -= units
        self.cut[line.order] = self.cut.get(line.order, 0) + units
        self.sim.emit("SHORTED", line.order.name, line.item, units)

    def on_step(self, step):
        if step != "TALLY":
            return
        sim = self.sim
        for order in sim.orders:
            if order.state != OPEN or (order.prio == 1 and self.params["urgent"] == "KEEP"):
                continue
            lines = [line for line in order.lines if self.due(line)]
            for line in lines:
                self.short(line)
            if not lines:
                continue
            if order.units() == 0:
                sim.terminate(order, CLOSED)
            elif order.units() == order.shipped():
                sim.terminate(order, SHIPPED)

    def order_fields(self, order):
        return [self.cut.get(order, 0)]
