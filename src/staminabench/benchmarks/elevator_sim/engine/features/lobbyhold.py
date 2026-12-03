"""Lobbyhold: a car open at the lobby with the direction UP waits for more riders: when its open ticks reach 0 and it
has fewer than `fill` riders and no call of another floor, it stays open one more doors step, at most `hold` times per
opening; with STANDBY only while another car is idle. A car under recall (fire) does not wait."""

from ..core_names import IDLE, UP
from ..feature import Feature

LOBBY = 0


class Lobbyhold(Feature):
    NAME = "lobbyhold"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.waits = {}  # car -> LOBBYWAIT events since its last OPEN event
        self.total = {}  # car -> LOBBYWAIT events in the run

    def on_open(self, car):
        self.waits[car] = 0

    def may_wait(self, car):
        sim = self.sim
        if car.floor != LOBBY or car.dir != UP or sim.riders_count(car) >= self.params["fill"]:
            return False
        if self.waits[car] >= self.params["hold"] or any(f != LOBBY for f, _ in sim.calls_of(car)):
            return False
        independent, fire = sim.feature("independent"), sim.feature("fire")
        if independent is not None and independent.applies(car):
            return False
        if fire is not None and fire.recalled(car):  # no passenger may board a car under recall
            return False
        return self.params["when"] == "ALWAYS" or any(c is not car and c.state == IDLE for c in sim.cars)

    def hold_door(self, car):
        if not self.may_wait(car):
            return False
        self.waits[car] += 1
        self.total[car] = self.total.get(car, 0) + 1
        self.sim.emit("LOBBYWAIT", car.name)
        car.left = 1
        return True

    def car_fields(self, car):
        return [self.total.get(car, 0)]
