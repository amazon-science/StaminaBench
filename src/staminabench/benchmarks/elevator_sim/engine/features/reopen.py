"""Reopen: the open ticks of a car grow back when passengers board it, back to the ticks it got when it opened
(RESET) or by one per passenger who boarded, within a total per opening (ADD)."""

from ..feature import Feature


class Reopen(Feature):
    NAME = "reopen"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.got = {}  # car -> open ticks it got at its last OPEN event
        self.spent = {}  # car -> ticks that mode ADD added since its last OPEN event
        self.boarded = {}  # car -> (tick, passengers who boarded it in the doors step of that tick)
        self.added = {}  # car -> ticks added in the run

    def on_open(self, car):
        self.got[car] = car.left
        self.spent[car] = 0

    def on_board(self, p, car):
        tick, n = self.boarded.get(car, (None, 0))
        self.boarded[car] = (self.sim.t, n + 1 if tick == self.sim.t else 1)

    def open_ticks(self, car, ticks):
        tick, n = self.boarded.get(car, (None, 0))
        if tick != self.sim.t:
            return ticks
        if self.params["mode"] == "RESET":
            new = max(ticks, self.got[car])
        else:
            add = max(0, min(n, self.params["max"] - self.got[car] - self.spent[car]))
            self.spent[car] += add
            new = ticks + add
        self.added[car] = self.added.get(car, 0) + new - ticks
        return new

    def car_fields(self, car):
        return [self.added.get(car, 0)]
