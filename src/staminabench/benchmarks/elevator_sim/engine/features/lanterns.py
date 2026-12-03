"""Lanterns: LANTERN events when a car shows the direction it will take, CHIME events when a car opens for one of
its calls, and a report line per car that counts them."""

from ..core_names import DOWN, NONE, OPEN, UP
from ..feature import Feature


class Lanterns(Feature):
    NAME = "lanterns"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {car: {UP: 0, DOWN: 0, "CHIME": 0} for car in sim.cars}

    def lantern(self, car, direction):
        self.sim.emit("LANTERN", car.name, car.floor, direction)
        self.count[car][direction] += 1

    def chimes(self, car):
        floor, d = car.floor, car.dir
        if self.params["chime"] == "CALL":
            return any(self.sim.assigned.get((floor, direction)) is car for direction in (UP, DOWN))
        return d != NONE and self.sim.assigned.get((floor, d)) is car

    def on_open(self, car):
        if self.chimes(car):
            self.sim.emit("CHIME", car.name, car.floor)
            self.count[car]["CHIME"] += 1
        if self.params["lantern"] == "OPEN" and car.dir != NONE:
            self.lantern(car, car.dir)

    def doors_instead(self, car):
        """The turn of `car` in the doors step: an open car with the direction NONE is about to take the direction
        of the first passenger of its waiting line who may board it (see Simulator.board_all)."""
        if car.state == OPEN and car.dir == NONE:
            first = next((p for p in self.sim.hall[car.floor] if self.sim.may_board(p, car)), None)
            if first is not None:
                self.lantern(car, first.direction())
        return False

    def report(self):
        return [" ".join(str(x) for x in ["LANTERNS", car.name, c[UP], c[DOWN], c["CHIME"]])
                for car, c in self.count.items()]
