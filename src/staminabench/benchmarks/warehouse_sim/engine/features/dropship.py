"""Dropship: when an order is placed, each of its lines whose item no lot has ever held (NEW), or whose item's lots have
no free unit (EMPTY), is drop-shipped: its units are ordered from the supplier and are on the way, allocated units
of the line that no task holds, until they arrive `lead` ticks later and become picked units, at the end of the
completion step. Units on the way of an order that terminates never arrive; an AMEND never cuts them."""

from ..feature import Feature


class Dropship(Feature):
    NAME = "dropship"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.way = {}  # line -> its units on the way, in the order of their DROPSHIP events
        self.arrives = {}  # line -> the tick at which its units on the way arrive
        self.ordered = {}  # item -> units that DROPSHIP events ordered

    def drops(self, line):
        lots = self.sim.lots_of(line.item)
        if self.params["when"] == "NEW":
            return not lots
        return sum(lot.free() for lot in lots) == 0

    def on_placed(self, order):
        sim = self.sim
        for line in order.lines:
            if not self.drops(line):
                continue
            units = line.need()
            line.alloc += units
            self.way[line] = units
            self.arrives[line] = sim.t + self.params["lead"]
            self.ordered[line.item] = self.ordered.get(line.item, 0) + units
            sim.emit("DROPSHIP", order.name, line.item, units)

    def lose(self, line, units):
        """`units` of the units on the way of `line` will never arrive."""
        line.alloc -= units
        self.way[line] -= units
        if self.way[line] == 0:
            del self.way[line]

    def uncut_units(self, line):
        return self.way.get(line, 0)

    def on_terminate(self, order):
        for line in order.lines:
            if line in self.way:
                self.lose(line, self.way[line])

    def on_step(self, step):
        if step != "COMPLETION":
            return
        sim = self.sim
        for line in [line for line in self.way if self.arrives[line] == sim.t]:
            units = self.way.pop(line)
            line.alloc -= units
            line.picked += units
            sim.emit("SUPPLIED", line.order.name, line.item, units)

    def item_fields(self, item):
        return [self.ordered.get(item, 0)]
