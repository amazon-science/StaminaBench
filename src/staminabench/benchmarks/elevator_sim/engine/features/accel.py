"""Accel: the travel to the first floor of a run, to a floor that is one of the car's stops, or to both, takes more
ticks."""

from ..core_names import step_of
from ..feature import Feature


class Accel(Feature):
    NAME = "accel"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.reached = None  # the car that has just reached a floor in the motion step and may go on past it
        self.added = {}  # car -> ticks that accel added to its travel

    def on_reach(self, car):
        self.reached = car

    def on_open(self, car):
        self.reached = None

    def on_halt(self, car):
        self.reached = None

    def on_step(self, step):
        self.reached = None

    def travel_ticks(self, car, ticks):
        first = self.reached is not car  # it departs: the floor is the first of a run
        self.reached = None
        mode = self.params["mode"]
        stop = car.floor + step_of(car.dir) in self.sim.stops(car)
        if not ((mode != "STOP" and first) or (mode != "START" and stop)):
            return ticks
        self.added[car] = self.added.get(car, 0) + self.params["extra"]
        return ticks + self.params["extra"]

    def car_fields(self, car):
        return [self.added.get(car, 0)]
