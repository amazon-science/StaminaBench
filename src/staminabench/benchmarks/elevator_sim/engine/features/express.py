"""Express: one car serves only the lobby and some floors; it takes only their calls and passes the others."""

from ..core_names import DOWN, UP
from ..feature import Feature


class Express(Feature):
    NAME = "express"

    def car(self):
        return self.sim.cars[0] if self.params["car"] == "A" else self.sim.cars[-1]

    def serves(self, floor):
        kind = self.params["serves"]
        if floor == 0:
            return True
        if kind == "HIGH":
            return floor >= self.params["low"]
        return floor % 2 == (1 if kind == "ODD" else 0)

    def boardable(self, floor, direction):
        """Whether a passenger who waits in the hall call of `floor` in `direction` has a destination it serves."""
        return any(p.direction() == direction and self.sim.in_call(p) and self.serves(p.dest)
                   for p in self.sim.hall[floor])

    def takes(self, floor, direction):
        """Whether the express car can take the hall call of `floor` in `direction` by the rules of express."""
        return self.serves(floor) and self.boardable(floor, direction)

    def eligible(self, car, floor, direction):
        return car is not self.car() or self.takes(floor, direction)

    def can_board(self, p, car):
        return car is not self.car() or (self.serves(car.floor) and self.serves(p.dest))

    def passes(self, car):
        return car is self.car() and not self.serves(car.floor)

    def on_close(self, car):
        if car is not self.car():
            return
        for direction in (UP, DOWN):
            if self.sim.assigned.get((car.floor, direction)) is car and not self.boardable(car.floor, direction):
                self.sim.unassign(car.floor, direction)
