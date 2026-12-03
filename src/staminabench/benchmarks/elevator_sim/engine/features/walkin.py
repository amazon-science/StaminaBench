"""Walkin: a passenger who has just begun to wait may not board, in that tick, a car that has been open since an
earlier tick (OPENED) or any car (FIRST); it may press the door button of an open car, which then stays open 1 tick
longer (press ON)."""

from ..core_names import NONE, OPEN, WAITING
from ..feature import Feature
from .doortime import CLOSING


class Walkin(Feature):
    NAME = "walkin"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.began = {}  # passenger -> tick at which it last began to wait
        self.last_open = {}  # car -> (its OPEN events, the tick of the last one)
        self.presses = {}  # car -> WALKIN events

    def on_open(self, car):
        self.last_open[car] = (car.opens, self.sim.t)

    def opened_before(self, car):
        """Whether the last OPEN event of `car` came at an earlier tick (a car whose OPEN event is being written has
        not been counted in on_open yet)."""
        count, tick = self.last_open.get(car, (0, None))
        return count == car.opens and tick is not None and tick < self.sim.t

    def blocks(self, p, car):
        if self.began.get(p) != self.sim.t:
            return False
        if self.params["mode"] == "FIRST":
            return True
        return car.state in (OPEN, CLOSING) and self.opened_before(car)

    def can_board(self, p, car):
        return not self.blocks(p, car)

    def on_call_event(self, p):
        self.began[p] = self.sim.t

    def on_wait(self, p):
        if self.params["press"] != "ON" or p.state != WAITING:
            return
        for car in self.sim.cars:
            if (car.state == OPEN and car.floor == p.floor and car.dir in (p.direction(), NONE)
                    and self.blocks(p, car)):
                self.sim.emit("WALKIN", p.name, car.name)
                self.presses[car] = self.presses.get(car, 0) + 1
                car.left += 1

    def car_fields(self, car):
        return [self.presses.get(car, 0)] if self.params["press"] == "ON" else []
