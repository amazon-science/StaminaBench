"""Service: the command SERVICE takes a car out of service for a number of ticks, at once or once it is empty."""

from ..core_names import IDLE, MOVING, NONE, OPEN
from ..feature import Feature

OUT = "OUT"


class Service(Feature):
    NAME = "service"
    COMMANDS = ("SERVICE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.pending = {}  # car -> ticks out of service, for a car that goes out later
        self.back_at = {}  # car -> tick at which it comes back, for a car that is out
        self.forced = set()  # cars that stop at the next floor they reach (mode NOW, moving)
        self.out_ticks = {}  # car -> ticks spent out of service

    def command(self, name, fields):
        car = self.sim.car_by_name.get(fields["car"])
        if car is None or car in self.pending or car in self.back_at:
            self.sim.emit("SERVICE_FAILED", fields["car"])
            return
        ticks = int(fields["ticks"])
        self.sim.emit("SERVICE", car.name)
        for floor, direction in self.sim.calls_of(car):
            self.sim.unassign(floor, direction)
        if car.state == IDLE and not car.riders:
            self.go_out(car, ticks)
            return
        self.pending[car] = ticks
        if self.params["mode"] == "NOW":
            if car.state == IDLE:  # it has riders: it lets them out at its floor first
                self.forced.add(car)
                self.sim.open(car)
            elif car.state == OPEN:
                for p in list(car.riders):
                    self.sim.alight(p, car)
                self.sim.close(car)
            elif car.state == MOVING:
                self.forced.add(car)

    def go_out(self, car, ticks):
        self.pending.pop(car, None)
        self.forced.discard(car)  # a car that goes out before its forced stop (express halts) has no stop left
        car.state = OUT
        car.dir = NONE
        self.back_at[car] = self.sim.t + ticks
        self.sim.emit("OUT", car.name, car.floor)

    def on_step(self, step):
        if step == "MOTION":  # the cars that come back do so at the start of the commands step
            for car in self.sim.cars:
                if self.back_at.get(car) == self.sim.t:
                    del self.back_at[car]
                    car.state = IDLE
                    car.idle_since = self.sim.t
                    self.sim.emit("BACK", car.name)
        elif step == "TALLY":
            for car in self.back_at:
                self.out_ticks[car] = self.out_ticks.get(car, 0) + 1

    def eligible(self, car, floor, direction):
        return car not in self.pending and car not in self.back_at

    def can_board(self, p, car):
        return car not in self.pending

    def stop_reason(self, car):
        return car in self.forced

    def open_direction(self, car, direction):
        return NONE if car in self.forced else direction

    def alights(self, p, car):
        return car in self.forced

    def on_open(self, car):
        self.forced.discard(car)

    def on_alight(self, p, car):
        if p.state is None:  # it alighted before its destination: it waits at that floor
            self.sim.begin_wait(p, car.floor)

    def on_close(self, car):
        if car in self.pending and self.params["mode"] == "NOW":
            self.go_out(car, self.pending[car])

    def depart_instead(self, car):
        if car in self.back_at:
            return True
        if car in self.pending and not car.riders:
            self.go_out(car, self.pending[car])
            return True
        return False

    def car_fields(self, car):
        return [self.out_ticks.get(car, 0)]
