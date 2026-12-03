"""Stock alerts: once per tick, at the end of the allocation step or of the commands step, an item with a need whose
stock (free units, or units on hand, of all its lots) is below `level` is short; a stretch of checks at which it is
short begins with SHORT and ends with RECOVERED."""

from ..feature import Feature


class Alerts(Feature):
    NAME = "alerts"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.stretch = {}  # item -> the number of checks of its stretch so far, while it is short
        self.alerts = 0  # SHORT events
        self.checks = 0  # pairs of a check and an item that was short at it

    def stock(self, item):
        lots = self.sim.lots_of(item)
        if self.params["count"] == "FREE":
            return sum(lot.free() for lot in lots)
        return sum(lot.qty for lot in lots)

    def on_step(self, step):
        if step != self.params["check"]:
            return
        sim = self.sim
        need = {}
        for order in sim.open_orders():
            for line in order.lines:
                need[line.item] = need.get(line.item, 0) + line.need()
        for item in sorted(set(need) | set(self.stretch)):
            stock = self.stock(item)
            short = need.get(item, 0) > 0 and stock < self.params["level"]
            if short:
                self.checks += 1
                if item not in self.stretch:
                    self.stretch[item] = 0
                    self.alerts += 1
                    sim.emit("SHORT", item, stock, need[item])
                self.stretch[item] += 1
            elif item in self.stretch:
                sim.emit("RECOVERED", item, self.stretch.pop(item))

    def report(self):
        return [f"ALERTS {self.alerts} {self.checks} {len(self.stretch)}"]
