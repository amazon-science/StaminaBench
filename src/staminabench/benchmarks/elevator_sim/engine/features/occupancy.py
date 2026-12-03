"""Occupancy: per car, the number of tally steps at which it had each number of riders (in every state, or only
while moving), and the tick at which the whole group had the most riders (the first or the last such tick)."""

from ..core_names import MOVING
from ..feature import Feature


class Occupancy(Feature):
    NAME = "occupancy"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.counts = {car: [0] * (sim.spec["capacity"] + 1) for car in sim.cars}  # car -> tally steps per riders
        self.busiest = None  # tick of the busiest tally step, or None while the group has had no rider
        self.most = 0  # the riders of the group at that tally step

    def on_step(self, step):
        if step != "TALLY":
            return
        sim = self.sim
        total = 0
        for car in sim.cars:
            n = sim.riders_count(car)
            assert n <= sim.spec["capacity"], f"car {car.name} has more riders than its capacity"
            total += n
            if self.params["states"] == "ALL" or car.state == MOVING:
                self.counts[car][n] += 1
        if total > self.most or (total == self.most and total > 0 and self.params["peak"] == "LAST"):
            self.busiest, self.most = sim.t, total

    def report(self):
        lines = [" ".join(str(x) for x in ["OCCUPANCY", car.name] + self.counts[car]) for car in self.sim.cars]
        lines.append(f"BUSIEST {'-' if self.busiest is None else self.busiest} {self.most}")
        return lines
