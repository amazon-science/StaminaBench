"""Trace: the command TRACE makes the simulator write a line per car at the end of the tally step of each of the
ticks it traces."""

from ..core_names import MOVING, OPEN
from ..feature import Feature

OPENING, CLOSING = "OPENING", "CLOSING"  # the car states of the feature doortime


class Trace(Feature):
    NAME = "trace"
    COMMANDS = ("TRACE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.ticks = set()  # the traced ticks
        self.last = {}  # car -> the fields floor to riders of its last TRACE line
        self.age = {}  # car -> (its state at the last tally step, tally steps in a row in that state)

    def command(self, name, fields):
        t, n = self.sim.t, int(fields["ticks"])
        self.ticks |= set(range(t, t + n))

    def left(self, car):
        """The ticks field of mode LEFT: ticks to the next floor, open ticks, opening or closing ticks, or 0."""
        if car.state in (MOVING, OPEN):
            return car.left
        if car.state in (OPENING, CLOSING):
            return self.sim.feature("doortime").left[car]
        return 0

    def on_step(self, step):
        if step != "TALLY":
            return
        for car in self.sim.cars:
            state, run = self.age.get(car, (None, 0))
            self.age[car] = (car.state, run + 1 if state == car.state else 1)
        if self.sim.t not in self.ticks:
            return
        for car in self.sim.cars:
            fields = (car.floor, car.state, car.dir, len(car.riders))
            if self.params["mode"] == "CHANGED" and self.last.get(car) == fields:
                continue
            self.last[car] = fields
            ticks = self.left(car) if self.params["field"] == "LEFT" else self.age[car][1]
            self.sim.emit("TRACE", car.name, *fields, ticks)
