"""Balk: a passenger who begins to wait at a floor where at least `limit` others wait (all of them, or those in its
direction) leaves at once, right after its CALL event."""

from ..core_names import LEFT, WAITING
from ..feature import Feature


class Balk(Feature):
    NAME = "balk"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.balked = 0

    def people(self, p):
        groups = self.sim.feature("groups")
        return groups.people_of(p) if groups is not None else 1

    def on_wait(self, p):
        if p.state != WAITING:  # a feature before it in registry order placed it already
            return
        same = self.params["count"] == "SAME"
        others = [q for q in self.sim.hall[p.floor] if q is not p and (not same or q.direction() == p.direction())]
        if sum(self.people(q) for q in others) >= self.params["limit"]:
            self.sim.emit("BALK", p.name, p.floor)
            self.balked += 1
            self.sim.terminate(p, LEFT)

    def report(self):
        return [f"BALKED {self.balked}"]
