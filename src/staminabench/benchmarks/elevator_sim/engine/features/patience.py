"""Patience: a waiting passenger gives up after it has waited long enough at its floor."""

from ..core_names import LEFT, WAITING
from ..feature import Feature


class Patience(Feature):
    NAME = "patience"
    CALL_KEYS = ("patience",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.limit = {}  # passenger -> its patience
        self.count = {}  # passenger -> its patience count at the floor where it waits
        self.gave_up = 0

    def on_call(self, p, fields):
        self.limit[p] = int(fields["patience"]) if "patience" in fields else self.params["limit"]

    def on_wait(self, p):
        self.count[p] = 0

    def counts(self, p):
        if self.params["counts"] == "ALL":
            return True
        return (p.floor, p.direction()) not in self.sim.assigned

    def on_step(self, step):
        if step != "TALLY":
            return
        waiting = sorted((p for p in self.sim.passengers if p.state == WAITING), key=lambda p: p.wno)
        for p in waiting:
            if self.counts(p):
                self.count[p] += 1
        for p in waiting:
            if p.state == WAITING and self.count[p] >= self.limit[p]:
                self.sim.emit("GIVEUP", p.name, p.floor)
                self.gave_up += 1
                self.sim.terminate(p, LEFT)

    def report(self):
        return [f"GAVEUP {self.gave_up}"]
