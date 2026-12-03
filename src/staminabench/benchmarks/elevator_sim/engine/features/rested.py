"""Rested: every car has an idle streak, the tally steps in a row at which it was IDLE; the dispatch policy RESTED
sends a hall call to the idle car with the largest idle streak, and to the nearest car (or the one with the fewest
calls) when no car is idle."""

from ..core_names import IDLE
from ..feature import Feature


class Rested(Feature):
    NAME = "rested"
    POLICIES = ("RESTED",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {car: 0 for car in sim.cars}  # car -> its idle streak
        self.longest = {car: 0 for car in sim.cars}  # car -> the largest idle streak it reached in a tally step

    def on_step(self, step):
        if step != "TALLY":
            return
        for car in self.sim.cars:
            self.count[car] = self.count[car] + 1 if car.state == IDLE else 0
            self.longest[car] = max(self.longest[car], self.count[car])

    def on_assign(self, floor, direction, car):
        if self.params["reset"] == "ASSIGN":
            self.count[car] = 0

    def pick(self, floor, direction, cars):
        sim = self.sim
        idle = [c for c in cars if c.state == IDLE]
        if idle:
            return sim.best(idle, lambda c: (-self.count[c], sim.distance(c, floor)))
        if self.params["others"] == "NEAREST":
            return sim.best(cars, lambda c: sim.distance(c, floor))
        return sim.best(cars, lambda c: (len(sim.calls_of(c)), sim.distance(c, floor)))

    def car_fields(self, car):
        return [self.longest[car]]
