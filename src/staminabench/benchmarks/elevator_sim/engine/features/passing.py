"""Passing: PASS events for the floors that a moving car goes on past, REVERSE events for the departures that turn
a car around, and a report line per car with its passes per floor."""

from ..core_names import NONE, opposite
from ..feature import Feature


class Passing(Feature):
    NAME = "passing"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.passed = {car: [0] * sim.n_floors for car in sim.cars}
        self.before = {}  # car -> the direction that a DEPART in the opposite one reverses

    def on_go_on(self, car):
        floor = car.floor
        if self.params["pass"] == "WAITING" and not any(p.direction() == car.dir for p in self.sim.hall[floor]):
            return
        self.sim.emit("PASS", car.name, floor)
        self.passed[car][floor] += 1

    def on_open(self, car):
        if self.params["reverse"] == "OPEN":
            self.before[car] = car.dir

    def on_depart(self, car):
        before = self.before.get(car, NONE)
        if before != NONE and car.dir == opposite(before):
            self.sim.emit("REVERSE", car.name, car.floor, car.dir)
        if self.params["reverse"] == "TRAVEL":
            self.before[car] = car.dir

    def report(self):
        return [" ".join(str(x) for x in ["PASSED", car.name] + self.passed[car]) for car in self.sim.cars]
