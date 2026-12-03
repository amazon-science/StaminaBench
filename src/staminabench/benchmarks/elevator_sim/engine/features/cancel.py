"""Cancel: the command CANCEL ends the trip of a waiting passenger at once, and of a rider at its next stop."""

from ..core_names import LEFT, OPEN, RIDING, WAITING
from ..feature import Feature
from .errands import AWAY


class Cancel(Feature):
    NAME = "cancel"
    COMMANDS = ("CANCEL",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.pending = set()  # riders who alight the next time their car opens
        self.cancelled = 0
        self.failed = 0

    def can_cancel(self, p):
        if p is None or p in self.pending:
            return False
        if p.state == RIDING:
            return self.params["riders"] == "NEXT"
        return p.state in (WAITING, AWAY)

    def command(self, name, fields):
        p = self.sim.by_name.get(fields["name"])
        if not self.can_cancel(p):
            self.failed += 1
            self.sim.emit("CANCEL_FAILED", fields["name"])
        elif p.state == RIDING:
            self.pending.add(p)
            if p.car.state == OPEN:
                self.sim.alight(p, p.car)
        else:
            self.cancel(p)

    def cancel(self, p):
        self.cancelled += 1
        self.sim.emit("CANCELLED", p.name)
        self.sim.terminate(p, LEFT)

    def alights(self, p, car):
        return p in self.pending

    def on_alight(self, p, car):
        if p in self.pending:
            self.pending.remove(p)
            if p.state is None:  # it alighted before its destination
                self.cancel(p)

    def report(self):
        return [f"CANCELS {self.cancelled} {self.failed}"]
