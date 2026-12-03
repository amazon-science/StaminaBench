"""Floor log: per floor, the OPEN events by direction, the HALT events and the ALIGHT events there, in a report line
per floor, by floor or the busiest floors first, with every floor or only the floors with an event."""

from ..core_names import DOWN, NONE, UP
from ..feature import Feature


class Floorlog(Feature):
    NAME = "floorlog"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.opens = [{UP: 0, DOWN: 0, NONE: 0} for _ in range(sim.n_floors)]  # floor -> OPEN events by direction
        self.halts = [0] * sim.n_floors
        self.alighted = [0] * sim.n_floors

    def on_open(self, car):
        self.opens[car.floor][car.dir] += 1  # the direction of its OPEN event, which no hook before changes

    def on_halt(self, car):
        self.halts[car.floor] += 1

    def on_alight(self, p, car):
        self.alighted[car.floor] += 1

    def report(self):
        rows = [[f, self.opens[f][UP], self.opens[f][DOWN], self.opens[f][NONE], self.halts[f], self.alighted[f]]
                for f in range(self.sim.n_floors)]
        if self.params["floors"] == "USED":
            rows = [row for row in rows if any(row[1:])]
        if self.params["order"] == "BUSY":
            rows.sort(key=lambda row: (-(row[1] + row[2] + row[3]), row[0]))
        return [" ".join(str(x) for x in ["FLOORLOG"] + row) for row in rows]
