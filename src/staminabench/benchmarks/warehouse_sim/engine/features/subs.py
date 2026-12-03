"""Subs: a SUB command makes item b a substitute for item a (and a for b, with way TWO): a line of a may also take
units from the lots of b, after the lots of a (AFTER) or with them in the order of the lot policy (MIXED)."""

from ..feature import Feature


class Subs(Feature):
    NAME = "subs"
    COMMANDS = ("SUB",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.subs = {}  # item -> its substitutes, in the order in which they became substitutes
        self.subbed = {}  # item -> units of its lots picked for lines of another item

    def command(self, name, fields):
        a, b = fields["item"], fields["with"]
        pairs = [(a, b), (b, a)] if self.params["way"] == "TWO" else [(a, b)]
        if a == b or b in self.subs.get(a, []):
            self.sim.emit("SUB_FAILED", a, b)
            return
        for x, y in pairs:
            self.subs.setdefault(x, []).append(y)
        self.sim.emit("SUB", a, b)

    def taking_lots(self, line, lots):
        sim = self.sim
        extra = [lot for item in self.subs.get(line.item, []) for lot in sim.usable_lots(line, item)]
        if self.params["order"] == "MIXED":
            return sim.lot_policy.lot_rank(lots + extra, line)
        return lots + extra

    def on_task_picked(self, task):
        if task.lot.item != task.line.item:
            self.subbed[task.lot.item] = self.subbed.get(task.lot.item, 0) + task.units

    def item_fields(self, item):
        return [self.subbed.get(item, 0)]
