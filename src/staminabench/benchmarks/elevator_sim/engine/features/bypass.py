"""Bypass: a loaded car goes on past the hall calls at the floors it reaches and takes no hall call."""

from ..core_names import DOWN, UP
from ..feature import Feature


class Bypass(Feature):
    NAME = "bypass"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {}  # car -> its BYPASS events

    def loaded(self, car):
        limit = self.sim.spec["capacity"] - (1 if self.params["load"] == "NEARLY" else 0)
        return len(car.riders) >= limit

    def eligible(self, car, floor, direction):
        return not self.loaded(car)

    def passes_calls(self, car):
        if not self.loaded(car):
            return False
        sim = self.sim
        sim.emit("BYPASS", car.name, car.floor)
        self.count[car] = self.count.get(car, 0) + 1
        if self.params["calls"] == "DROP":
            for direction in (UP, DOWN):
                if sim.assigned.get((car.floor, direction)) is car:
                    sim.unassign(car.floor, direction)
        return True

    def car_fields(self, car):
        return [self.count.get(car, 0)]
