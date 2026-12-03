"""Earthquake: the command QUAKE stops every moving car at the next floor it reaches, lets every rider out, and for a
number of ticks no call is assigned, no passenger boards and no car departs."""

from ..core_names import LEFT, MOVING, NONE, OPEN
from ..feature import Feature


class Earthquake(Feature):
    NAME = "earthquake"
    COMMANDS = ("QUAKE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.end = None  # the tick at which the quake ends, while a quake lasts
        self.quake_ticks = 0  # ticks at whose tally step a quake lasted

    def shaken(self, car):
        """Whether the rules of the quake act on `car`: a quake lasts and the car is not under recall."""
        fire = self.sim.feature("fire")
        return self.end is not None and not (fire is not None and fire.recalled(car))

    def command(self, name, fields):
        self.end = max(self.end or 0, self.sim.t + int(fields["ticks"]))
        self.sim.emit("QUAKE", self.end)
        if self.params["calls"] == "DROP":
            for floor, direction in list(self.sim.assigned):
                self.sim.unassign(floor, direction)
        for car in self.sim.cars:
            if car.state == OPEN and self.shaken(car):
                car.dir = NONE
                for p in list(car.riders):
                    self.out(p, car)

    def out(self, p, car):
        """The rider `p` of the shaken `car` leaves it, at the car's floor."""
        if self.params["riders"] == "LEAVE":
            self.sim.emit("ESCAPE", p.name, car.name)
            self.sim.terminate(p, LEFT)
        else:
            self.sim.alight(p, car)

    def eligible(self, car, floor, direction):
        return self.end is None

    def can_board(self, p, car):
        return self.end is None

    def on_reach(self, car):
        if car.state == MOVING and self.shaken(car):
            self.sim.open(car)

    def open_direction(self, car, direction):
        return NONE if self.shaken(car) else direction

    def alights(self, p, car):
        return self.params["riders"] == "WAIT" and self.shaken(car)

    def on_alight(self, p, car):
        if p.state is None and self.alights(p, car):  # it alighted before its destination: it waits at that floor
            self.sim.begin_wait(p, car.floor)

    def on_open(self, car):
        if self.params["riders"] == "LEAVE" and self.shaken(car):
            for p in list(car.riders):
                self.out(p, car)

    def depart_instead(self, car):
        if not self.shaken(car):
            return False
        if car.riders:
            self.sim.open(car)
        return True

    def on_step(self, step):
        if step == "MOTION" and self.end == self.sim.t:  # the quake ends at the start of the commands step
            self.end = None
            self.sim.emit("QUAKE_END")
        elif step == "TALLY" and self.end is not None:
            self.quake_ticks += 1

    def report(self):
        return [f"QUAKETIME {self.quake_ticks}"]
