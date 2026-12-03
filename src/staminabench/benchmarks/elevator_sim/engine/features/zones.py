"""Zones: each car has a zone of floors; the assignment step gives a hall call only to the cars whose zone holds its
floor (STRICT), or to them while one of them is idle (PREFER)."""

from ..core_names import IDLE
from ..feature import Feature


class Zones(Feature):
    NAME = "zones"

    def zone(self, car):
        """The floors of the zone of `car`: the lobby and one of the parts of floors 1 to top, from the bottom up in
        car order (UP) or from the top down (DOWN); the topmost part also holds the floors left over."""
        n, top = len(self.sim.cars), self.sim.n_floors - 1
        size = top // n
        part = car.index if self.params["order"] == "UP" else n - 1 - car.index
        last = top if part == n - 1 else (part + 1) * size
        return {0} | set(range(part * size + 1, last + 1))

    def holds(self, car, floor, direction):
        if floor in self.zone(car):
            return True
        express = self.sim.feature("express")
        return (express is not None and floor in self.zone(express.car())
                and not express.takes(floor, direction))

    def eligible(self, car, floor, direction):
        return self.params["mode"] != "STRICT" or self.holds(car, floor, direction)

    def candidates(self, floor, direction, cars):
        if self.params["mode"] == "STRICT":
            return cars
        inside = [c for c in cars if self.holds(c, floor, direction)]
        return inside if any(c.state == IDLE for c in inside) else cars
