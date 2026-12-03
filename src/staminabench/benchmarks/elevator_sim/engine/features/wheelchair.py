"""Wheelchair: a passenger with the key chair=1 counts as 2 riders (SHARE) or as a full car (ALONE), and a car holds
its door open longer when it opens with a wheelchair rider and when a wheelchair passenger boards it."""

from ..core_names import OPEN
from ..feature import Feature


class Wheelchair(Feature):
    NAME = "wheelchair"
    CALL_KEYS = ("chair",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.chair = set()  # the wheelchair passengers
        self.opening = {}  # car -> open ticks that its last opening adds (set when it opens, counted in on_open)
        self.held = {}  # car -> open ticks that the rules on wheelchair passengers added

    def on_call(self, p, fields):
        if fields.get("chair") == "1":
            self.chair.add(p)

    def counts_as(self, p, n):
        if p not in self.chair:
            return n
        capacity = self.sim.spec["capacity"]
        return capacity if self.params["mode"] == "ALONE" else min(n + 1, capacity)

    def fits(self, p, car):
        return self.sim.riders_count(car) + self.sim.counts_as(p) <= self.sim.spec["capacity"]

    def dwell_ticks(self, car, ticks):
        # Asked as the car opens, before its riders alight.
        extra = self.params["extra"] if any(p in self.chair for p in car.riders) else 0
        self.opening[car] = extra
        return ticks + extra

    def add(self, car, extra):
        self.held[car] = self.held.get(car, 0) + extra

    def on_open(self, car):
        self.add(car, self.opening.pop(car, 0))

    def on_board(self, p, car):
        if p in self.chair and car.state == OPEN:
            car.left += self.params["extra"]
            self.add(car, self.params["extra"])

    def car_fields(self, car):
        return [self.held.get(car, 0)]
