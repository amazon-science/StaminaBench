"""Eta: the estimated time of arrival of a car at the floor of a hall call. The dispatch policy ETA sends the call to
the car with the smallest ETA, and every car sums its ETAs at its ASSIGN events, whatever the policy."""

from ..core_names import MOVING, NONE, OPEN, beyond, step_of
from ..feature import Feature


class Eta(Feature):
    NAME = "eta"
    POLICIES = ("ETA",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.total = {}  # car -> the sum of its ETAs at its ASSIGN events

    def start(self, car):
        """The start floor of `car` and S, the ticks before it can set off from there."""
        if car.state == MOVING:
            return car.floor + step_of(car.dir), car.left
        if car.state == OPEN:
            return car.floor, car.left
        return car.floor, 0

    def on_way(self, car, start, floor, direction):
        if self.params["way"] == "SAME" and direction != car.dir:
            return False
        return floor == start or beyond(start, floor, car.dir)

    def counted(self, car, counts):
        """K: the stops of `car` for which `counts` holds, or its riders whose destination is such a floor."""
        if self.params["count"] == "STOPS":
            return sum(1 for s in self.sim.stops(car) if counts(s))
        return sum(1 for p in car.riders if counts(p.dest))

    def eta(self, car, floor, direction):
        x, e = car.floor, car.dir
        start, ticks = self.start(car)
        if e == NONE:
            length, k = abs(start - floor), 0
        elif self.on_way(car, start, floor, direction):
            length = abs(start - floor)
            k = self.counted(car, lambda s: beyond(x, s, e) and beyond(s, floor, e))
        else:
            ends = [start] + [s for s in self.sim.stops(car) | {floor} if beyond(x, s, e)]
            turn = max(ends, key=lambda f: abs(f - x))
            length = abs(turn - start) + abs(turn - floor)
            k = self.counted(car, lambda s: beyond(x, s, e) and s != floor)
        return ticks + self.sim.spec["travel"] * length + self.sim.spec["dwell"] * k

    def pick(self, floor, direction, cars):
        return self.sim.best(cars, lambda c: self.eta(c, floor, direction))

    def on_assign(self, floor, direction, car):
        self.total[car] = self.total.get(car, 0) + self.eta(car, floor, direction)

    def car_fields(self, car):
        return [self.total.get(car, 0)]
