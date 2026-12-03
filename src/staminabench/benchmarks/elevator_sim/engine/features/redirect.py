"""Redirect: the command GOTO gives a waiting passenger, a rider or a passenger on an errand a new destination."""

from ..core_names import OPEN, RIDING, WAITING
from ..feature import Feature
from .errands import AWAY


class Redirect(Feature):
    NAME = "redirect"
    COMMANDS = ("GOTO",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.gotos = {}  # passenger -> its GOTO events

    def may_go(self, p, to):
        if p is None or to == p.dest:
            return False
        if p.state == WAITING:
            return to != p.floor
        if p.state == RIDING:
            cancel = self.sim.feature("cancel")
            return cancel is None or p not in cancel.pending
        if p.state == AWAY:
            return to != self.sim.feature("errands").away[p][0]
        return False

    def command(self, name, fields):
        p = self.sim.by_name.get(fields["name"])
        to = int(fields["to"])
        if not self.may_go(p, to):
            self.sim.emit("GOTO_FAILED", fields["name"])
            return
        self.sim.emit("GOTO", p.name, to)
        self.gotos[p] = self.gotos.get(p, 0) + 1
        if p.state == WAITING:
            self.wait_for(p, to)
        elif p.state == RIDING:
            self.ride_to(p, to)
        else:
            p.dest = to

    def wait_for(self, p, to):
        floor = p.floor
        turns = (to > floor) != (p.dest > floor)
        if not turns and self.params["same"] == "KEEP":
            p.dest = to
            self.sim.refresh_call(floor, p.direction())  # it no longer counts when `to` is closed (floorclose)
            return
        self.sim.leave_hall(p)
        p.dest = to
        self.sim.begin_wait(p, floor)

    def ride_to(self, p, to):
        p.dest = to
        if p.car.floor == to and p.car.state == OPEN:
            self.sim.alight(p, p.car)

    def depart_instead(self, car):
        """An idle car with a rider for its floor (after a GOTO) opens its door there."""
        if any(p.dest == car.floor for p in car.riders):
            self.sim.open(car)
            return True
        return False

    def passenger_fields(self, p):
        return [self.gotos.get(p, 0)]
