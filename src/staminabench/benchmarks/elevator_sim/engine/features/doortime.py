"""Doortime: opening and closing a door take ticks, with the car states OPENING and CLOSING; a closing car may
reopen for a passenger who begins to wait at its floor."""

from ..core_names import NONE, OPEN, WAITING
from ..feature import Feature

OPENING, CLOSING = "OPENING", "CLOSING"


class Doortime(Feature):
    NAME = "doortime"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.left = {}  # car -> opening or closing ticks left, while OPENING or CLOSING
        self.done = set()  # cars whose door finished opening or closing: the core's open or close goes ahead
        self.door_ticks = {}  # car -> ticks at whose tally step it was OPENING or CLOSING

    def open_instead(self, car):
        return self.begin(car, OPENING, self.params["opening"])

    def close_instead(self, car):
        return self.begin(car, CLOSING, self.params["closing"])

    def begin(self, car, state, ticks):
        if car in self.done:
            return False
        car.state = state
        self.left[car] = ticks
        self.sim.emit(state, car.name, car.floor)
        return True

    def doors_instead(self, car):
        if car.state not in (OPENING, CLOSING):
            return False
        self.left[car] -= 1
        if self.left[car] == 0:
            del self.left[car]
            self.done.add(car)
            if car.state == OPENING:
                self.sim.open(car)
            else:
                self.sim.close(car)
            self.done.discard(car)
        return True

    def reopen(self, car):
        """The CLOSING `car` reopens: it is OPEN again with the core's open ticks, keeping its direction."""
        del self.left[car]
        car.state = OPEN
        car.left = self.sim.spec["dwell"]
        self.sim.emit("REOPEN", car.name)

    def on_wait(self, p):
        if self.params["reopen"] != "ON" or p.state != WAITING:
            return
        for car in self.sim.cars:
            if (car.state == CLOSING and car.floor == p.floor and car.dir in (NONE, p.direction())
                    and self.sim.has_room(car) and self.sim.may_board(p, car)):
                self.reopen(car)

    def before_command(self, name, fields):
        """A SERVICE command (mode NOW) treats an OPENING or CLOSING car as an OPEN one: its door is open at once."""
        if name != "SERVICE":
            return
        service = self.sim.feature("service")
        car = self.sim.car_by_name.get(fields["car"])
        if (service.params["mode"] == "NOW" and car is not None and car.state in (OPENING, CLOSING)
                and car not in service.pending):
            del self.left[car]
            car.state = OPEN

    def on_step(self, step):
        if step == "TALLY":
            for car in self.sim.cars:
                if car.state in (OPENING, CLOSING):
                    self.door_ticks[car] = self.door_ticks.get(car, 0) + 1

    def car_fields(self, car):
        return [self.door_ticks.get(car, 0)]
