"""Counts: a COUNT command counts an item for some ticks; its lots offer nothing and/or its waiting tasks are frozen
until the count ends."""

from ..feature import Feature


class Counts(Feature):
    NAME = "counts"
    COMMANDS = ("COUNT",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.until = {}  # item being counted -> the tick at which its count ends
        self.counted = {}  # item -> its COUNTED events

    def command(self, name, fields):
        sim = self.sim
        item, ticks = fields["item"], int(fields["ticks"])
        if item in self.until and self.params["again"] == "FAIL":
            sim.emit("COUNT_FAILED", item)
            return
        self.until[item] = self.until.get(item, sim.t) + ticks
        sim.emit("COUNTING", item, self.until[item])

    def usable(self, lot, line):
        return self.params["mode"] == "TASKS" or lot.item not in self.until

    def can_take(self, picker, task):
        return self.params["mode"] == "LOTS" or task.lot.item not in self.until

    def on_step(self, step):
        if step != "COMPLETION":
            return
        sim = self.sim
        for item in sorted(item for item, end in self.until.items() if end == sim.t):
            del self.until[item]
            self.counted[item] = self.counted.get(item, 0) + 1
            sim.emit("COUNTED", item, sum(lot.qty for lot in sim.lots_of(item)))

    def item_fields(self, item):
        return [self.counted.get(item, 0)]
