"""Collective: the dispatch policy COLLECTIVE prefers the cars that are coming toward a hall call in its direction,
then the idle cars; every car counts the ASSIGN events at which it was coming toward the call, whatever the policy."""

from ..core_names import IDLE, MOVING, OPEN, beyond
from ..feature import Feature


class Collective(Feature):
    NAME = "collective"
    POLICIES = ("COLLECTIVE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.coming_calls = {}  # car -> its ASSIGN events at which it was coming toward the call

    def coming(self, car, floor, direction):
        states = (MOVING, OPEN) if self.params["open"] == "COMING" else (MOVING,)
        return car.state in states and car.dir == direction and beyond(car.floor, floor, direction)

    def group(self, car, floor, direction):
        """The rank of the group of `car`: 0 first."""
        if self.coming(car, floor, direction):
            return 0 if self.params["first"] == "COMING" else 1
        if car.state == IDLE:
            return 1 if self.params["first"] == "COMING" else 0
        return 2

    def pick(self, floor, direction, cars):
        sim = self.sim
        return sim.best(cars, lambda c: (self.group(c, floor, direction), sim.distance(c, floor)))

    def on_assign(self, floor, direction, car):
        if self.coming(car, floor, direction):
            self.coming_calls[car] = self.coming_calls.get(car, 0) + 1

    def car_fields(self, car):
        return [self.coming_calls.get(car, 0)]
