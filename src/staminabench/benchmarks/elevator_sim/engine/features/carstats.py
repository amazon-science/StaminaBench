"""Car statistics: CAR fields that count the departures, halts and riders of a car and its ticks by state."""

from ..core_names import IDLE, MOVING, OPEN
from ..feature import Feature

COUNTS = ("departs", "halts", "carried", "most", "moving", "open", "idle")


class Carstats(Feature):
    NAME = "carstats"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {car: dict.fromkeys(COUNTS, 0) for car in sim.cars}
        self.aboard = {}  # car -> its riders at the start of the tick, for a car that is moving then (mode FLOORS)

    def on_depart(self, car):
        self.count[car]["departs"] += 1

    def on_reach(self, car):
        if self.params["carried"] == "FLOORS":
            self.count[car]["carried"] += self.aboard[car]

    def on_halt(self, car):
        self.count[car]["halts"] += 1

    def on_board(self, p, car):
        count = self.count[car]
        if self.params["carried"] == "BOARDS":
            count["carried"] += 1
        count["most"] = max(count["most"], len(car.riders))

    def on_step(self, step):
        if step == "START":  # the riders that a moving car carries to the floor it reaches in this tick
            self.aboard = {car: len(car.riders) for car in self.sim.cars if car.state == MOVING}
        if step != "TALLY":
            return
        for car in self.sim.cars:
            if car.state == MOVING and (self.params["moving"] == "ALL" or car.riders):
                self.count[car]["moving"] += 1
            elif car.state == OPEN:
                self.count[car]["open"] += 1
            elif car.state == IDLE:
                self.count[car]["idle"] += 1

    def car_fields(self, car):
        return [self.count[car][key] for key in COUNTS]
