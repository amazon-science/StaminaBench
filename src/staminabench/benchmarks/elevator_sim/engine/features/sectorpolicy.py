"""Sectorpolicy: the floors are split into one sector per car; the dispatch policy SECTOR gives a hall call to a car
in the sector of its floor when it can, else to the nearest car; every car counts the calls assigned to it while it
was in their sector."""

from ..core_names import MOVING, step_of
from ..feature import Feature


class Sectorpolicy(Feature):
    NAME = "sectorpolicy"
    POLICIES = ("SECTOR",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.in_sector_calls = {car: 0 for car in sim.cars}

    def sector(self, floor):
        return floor * len(self.sim.cars) // self.sim.n_floors

    def position(self, car):
        """The floor of `car`, or with `position` NEXT, for a moving car, the next floor it reaches."""
        if self.params["position"] == "NEXT" and car.state == MOVING:
            return car.floor + step_of(car.dir)
        return car.floor

    def distance(self, car, floor):
        return abs(self.position(car) - floor)

    def in_sector(self, car, floor):
        return self.sector(self.position(car)) == self.sector(floor)

    def pick(self, floor, direction, cars):
        sim = self.sim
        inside = [c for c in cars if self.in_sector(c, floor)]
        if not inside:
            return sim.best(cars, lambda c: self.distance(c, floor))
        if self.params["rank"] == "LEAST":
            return sim.best(inside, lambda c: (len(sim.calls_of(c)), self.distance(c, floor)))
        return sim.best(inside, lambda c: self.distance(c, floor))

    def on_assign(self, floor, direction, car):
        if self.in_sector(car, floor):
            self.in_sector_calls[car] += 1

    def car_fields(self, car):
        return [self.in_sector_calls[car]]
