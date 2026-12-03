"""Stopsrule: the dispatch policy STOPS gives a hall call to the car with the fewest stops, then the nearest; every
car sums the number of its stops over the tally steps."""

from ..feature import Feature


class Stopsrule(Feature):
    NAME = "stopsrule"
    POLICIES = ("STOPS",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.stop_sum = {car: 0 for car in sim.cars}

    def count(self, car, floor):
        """The number of stops of `car` that the policy compares for a call of `floor`, by the parameter `count`:
        ALL its stops, its stops OTHER than its floor, or its stops WITH the floor of the call."""
        stops = self.sim.stops(car)
        if self.params["count"] == "OTHER":
            stops = stops - {car.floor}
        elif self.params["count"] == "WITH":
            stops = stops | {floor}
        return len(stops)

    def pick(self, floor, direction, cars):
        sim = self.sim
        return sim.best(cars, lambda c: (self.count(c, floor), sim.distance(c, floor)))

    def on_step(self, step):
        if step == "TALLY":
            for car in self.sim.cars:
                self.stop_sum[car] += len(self.sim.stops(car))

    def car_fields(self, car):
        return [self.stop_sum[car]]
