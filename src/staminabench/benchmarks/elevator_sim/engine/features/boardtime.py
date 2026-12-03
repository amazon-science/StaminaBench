"""Boardtime: at most `rate` passengers board a car in one doors step; a car whose boarding the rate cut may keep
its open ticks for that step."""

from ..feature import Feature


class Boardtime(Feature):
    NAME = "boardtime"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.boarded = {}  # car -> (tick, passengers who boarded it in the doors step of that tick)
        self.cuts = {}  # car -> doors steps in which the rate cut its boarding

    def boardings(self, car):
        tick, n = self.boarded.get(car, (None, 0))
        return n if tick == self.sim.t else 0

    def fits(self, p, car):
        return self.boardings(car) < self.params["rate"]

    def on_board(self, p, car):
        self.boarded[car] = (self.sim.t, self.boardings(car) + 1)

    def cut(self, car):
        sim = self.sim
        return self.boardings(car) == self.params["rate"] and any(
            p.direction() == car.dir and sim.may_board(p, car) for p in sim.hall[car.floor])

    def keeps_open_ticks(self, car):
        return self.params["mode"] == "KEEP" and self.cut(car)

    def open_ticks(self, car, ticks):
        if self.cut(car):
            self.cuts[car] = self.cuts.get(car, 0) + 1
        return ticks

    def car_fields(self, car):
        return [self.cuts.get(car, 0)]
