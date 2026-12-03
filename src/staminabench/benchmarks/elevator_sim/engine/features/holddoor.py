"""Holddoor: the command HOLD gives a car more open ticks: an open car at once, an idle car opens for it, a moving
car at its next opening or not at all (a parameter)."""

from ..core_names import IDLE, MOVING, OPEN
from ..feature import Feature
from .doortime import CLOSING, OPENING


class Holddoor(Feature):
    NAME = "holddoor"
    COMMANDS = ("HOLD",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.pending = {}  # car -> open ticks it gets on top at its next OPEN event
        self.holds = {}  # car -> HOLD events

    def command(self, name, fields):
        sim = self.sim
        car = sim.car_by_name.get(fields["car"])
        n = int(fields["ticks"])
        later = (MOVING,) if self.params["moving"] == "NEXT" else ()
        if car is None or car.state not in (OPEN, IDLE, OPENING, CLOSING) + later:
            sim.emit("HOLD_FAILED", fields["car"])
            return
        sim.emit("HOLD", car.name)
        self.holds[car] = self.holds.get(car, 0) + 1
        if car.state == OPEN:
            car.left += n
        elif car.state == CLOSING:
            sim.feature("doortime").reopen(car)
            car.left += n
        else:
            self.pending[car] = self.pending.get(car, 0) + n
            if car.state == IDLE:
                sim.open(car)

    def dwell_ticks(self, car, ticks):
        return ticks + self.pending.pop(car, 0)

    def car_fields(self, car):
        return [self.holds.get(car, 0)]
