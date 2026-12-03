"""Timeline: in the tally step of every tick that is a multiple of `every`, a STATUS event with the open orders, their
need, the waiting tasks, the busy pickers and the free units (or units on hand) of all lots; by a parameter, only
when it differs from the last STATUS event. A report line counts the STATUS events and the skipped status ticks."""

from ..core_names import BUSY
from ..feature import Feature


class Timeline(Feature):
    NAME = "timeline"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.last = None  # the fields of the last STATUS event
        self.written = 0
        self.skipped = 0  # status ticks without a STATUS event, as nothing changed

    def status(self):
        sim = self.sim
        orders = sim.open_orders()
        stock = sum(lot.free() if self.params["stock"] == "FREE" else lot.qty for lot in sim.lots)
        return (len(orders), sum(o.need() for o in orders), len(sim.waiting_tasks()),
                sum(p.state == BUSY for p in sim.pickers), stock)

    def on_step(self, step):
        if step != "TALLY" or self.sim.t % self.params["every"] != 0:
            return
        fields = self.status()
        if self.params["repeat"] == "CHANGED" and fields == self.last:
            self.skipped += 1
            return
        self.last = fields
        self.written += 1
        self.sim.emit("STATUS", *fields)

    def report(self):
        return [f"TIMELINE {self.written} {self.skipped}"]
