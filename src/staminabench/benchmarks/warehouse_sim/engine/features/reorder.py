"""Reorder: at the end of every allocation step, an item whose position is below its reorder point is ordered from
the supplier; the units arrive later as a RECEIVE command."""

from ..feature import Feature


class Reorder(Feature):
    NAME = "reorder"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.arrivals = []  # (tick, item, units), in the order of their REORDER events
        self.pending = {}  # item -> units ordered that have not arrived

    def position(self, item):
        sim = self.sim
        expiry = sim.feature("expiry")
        free = sum(lot.free() for lot in sim.lots_of(item) if expiry is None or lot not in expiry.expired)
        position = free + self.pending.get(item, 0)
        if self.params["need"] == "COUNT":
            position -= sum(line.need() for o in sim.open_orders() for line in o.lines if line.item == item)
        return position

    def on_step(self, step):
        if step != "ALLOCATION":
            return
        sim, p = self.sim, self.params
        for item in sorted(sim.items):
            position = self.position(item)
            if position >= p["point"]:
                continue
            units = p["batch"] if p["size"] == "FIXED" else p["point"] + p["batch"] - position
            self.pending[item] = self.pending.get(item, 0) + units
            self.arrivals.append((sim.t + p["lead"], item, units))
            sim.emit("REORDER", item, units)

    def before_step(self, step):
        if step != "COMMANDS":
            return
        sim = self.sim
        due = [a for a in self.arrivals if a[0] == sim.t]
        self.arrivals = [a for a in self.arrivals if a[0] != sim.t]
        for _, item, units in due:
            self.pending[item] -= units
            sim.receive({"at": str(sim.t), "item": item, "qty": str(units)})

    def item_fields(self, item):
        return [self.pending.get(item, 0)]
