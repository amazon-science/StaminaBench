"""Breakdowns: the command BREAK stops a car where it is for a number of ticks; it then goes on from where it was."""

from ..core_names import IDLE, MOVING, OPEN
from ..feature import Feature

BROKEN = "BROKEN"


class Breakdowns(Feature):
    NAME = "breakdowns"
    COMMANDS = ("BREAK",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.was = {}  # car -> the state it had when it broke down, while it is broken
        self.repair_at = {}  # car -> tick of its repair, while it is broken
        self.broken_ticks = {}  # car -> ticks at whose tally step it was broken

    def command(self, name, fields):
        car = self.sim.car_by_name.get(fields["car"])
        if car is None or car.state not in (IDLE, MOVING, OPEN):
            self.sim.emit("BREAK_FAILED", fields["car"])
            return
        self.sim.emit("BROKEN", car.name)
        if self.params["calls"] == "DROP":
            for floor, direction in self.sim.calls_of(car):
                self.sim.unassign(floor, direction)
        self.was[car] = car.state
        self.repair_at[car] = self.sim.t + int(fields["ticks"])
        car.state = BROKEN  # no step acts on it: its ticks to the next floor or its open ticks stay as they are

    def on_step(self, step):
        if step == "MOTION":  # repairs happen at the start of the commands step, after the cars that come back
            for car in self.sim.cars:
                if self.repair_at.get(car) == self.sim.t:
                    self.repair(car)
        elif step == "TALLY":
            for car in self.repair_at:
                self.broken_ticks[car] = self.broken_ticks.get(car, 0) + 1

    def repair(self, car):
        del self.repair_at[car]
        car.state = self.was.pop(car)
        self.sim.emit("REPAIRED", car.name)
        service = self.sim.feature("service")
        if service is not None and car in service.pending:
            self.resume_service(service, car)

    def resume_service(self, service, car):
        """A repaired car that is going out of service: the rules of a SERVICE command for the state it got back."""
        if car.state == IDLE and not car.riders:
            service.go_out(car, service.pending[car])
        elif service.params["mode"] == "NOW":
            if car.state == IDLE:
                service.forced.add(car)
                self.sim.open(car)
            elif car.state == OPEN:
                for p in list(car.riders):
                    self.sim.alight(p, car)
                self.sim.close(car)
            else:
                service.forced.add(car)

    def eligible(self, car, floor, direction):
        return self.params["calls"] == "KEEP" or car not in self.repair_at

    def car_fields(self, car):
        return [self.broken_ticks.get(car, 0)]
