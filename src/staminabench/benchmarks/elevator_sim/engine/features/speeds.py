"""Speeds: loaded cars, one car, or cars moving up take 1 more tick per floor."""

from ..core_names import UP
from ..feature import Feature


class Speeds(Feature):
    NAME = "speeds"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.slow = {}  # car -> floors to whose travel speeds added a tick

    def slow_car(self):
        return self.sim.cars[0] if self.params["car"] == "A" else self.sim.cars[-1]

    def is_slow(self, car):
        mode = self.params["mode"]
        if mode == "LOADED":
            return len(car.riders) >= self.params["heavy"]
        if mode == "CAR":
            return car is self.slow_car()
        return car.dir == UP

    def travel_ticks(self, car, ticks):
        if not self.is_slow(car):
            return ticks
        self.slow[car] = self.slow.get(car, 0) + 1
        return ticks + 1

    def car_fields(self, car):
        return [self.slow.get(car, 0)]
