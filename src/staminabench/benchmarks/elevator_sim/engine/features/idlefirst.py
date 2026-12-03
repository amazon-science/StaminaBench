"""Idlefirst: the dispatch policy IDLEFIRST gives a hall call to the nearest idle car, and when no car is idle, to the
car with the fewest calls (or the nearest car); every car counts the calls assigned to it while it was idle."""

from ..core_names import IDLE
from ..feature import Feature


class Idlefirst(Feature):
    NAME = "idlefirst"
    POLICIES = ("IDLEFIRST",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.idle_calls = {car: 0 for car in sim.cars}

    def idle(self, car):
        """Whether the policy takes `car` as idle: IDLE, or with `idle` FREE, IDLE with no stops."""
        return car.state == IDLE and (self.params["idle"] == "IDLE" or not self.sim.stops(car))

    def pick(self, floor, direction, cars):
        sim = self.sim
        idle = [c for c in cars if self.idle(c)]
        if idle:
            return sim.best(idle, lambda c: sim.distance(c, floor))
        if self.params["fallback"] == "LEAST":
            return sim.best(cars, lambda c: (len(sim.calls_of(c)), sim.distance(c, floor)))
        return sim.best(cars, lambda c: sim.distance(c, floor))

    def on_assign(self, floor, direction, car):
        if car.state == IDLE:
            self.idle_calls[car] += 1

    def car_fields(self, car):
        return [self.idle_calls[car]]
