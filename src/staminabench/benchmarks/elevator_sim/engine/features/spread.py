"""Spread: when idle cars with no work stand at the same floor, all but one of them move away, to the nearest floor
above with no car, or halfway into the larger gap between the cars."""

from .downpeak import at_parking_floor, free, in_peak, sendable
from .parking import Sending


class Spread(Sending):
    NAME = "spread"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.free_count = {car: 0 for car in sim.cars}  # car -> the tally steps in a row in which it was free
        self.spreads = {car: 0 for car in sim.cars}  # car -> its SPREAD events

    def opens(self):
        return False

    def spread_floor(self, car):
        sim, f = self.sim, car.floor
        allowed = sendable(sim, car)
        floors = [c.floor for c in sim.cars]
        if self.params["move"] == "UP":
            above = [g for g in allowed if g > f and g not in floors]
            below = [g for g in allowed if g < f and g not in floors]
            return min(above) if above else max(below, default=None)
        a = min((g for g in floors if g > f), default=sim.n_floors - 1)
        b = max((g for g in floors if g < f), default=0)
        g = f + (a - f) // 2 if a - f >= f - b else f - (f - b) // 2
        return g if g != f and g in allowed else None

    def on_step(self, step):
        super().on_step(step)
        if step != "TALLY":
            return
        sim = self.sim
        cars = [c for c in sim.cars if free(sim, c)]  # decided once, before any car is sent
        for car in sim.cars:
            self.free_count[car] = self.free_count[car] + 1 if car in cars else 0
        if in_peak(sim):
            return
        for car in cars:
            mates = [c for c in cars if c.floor == car.floor]
            if len(mates) < 2 or car is self.stayer(mates) or at_parking_floor(sim, car):
                continue
            floor = self.spread_floor(car)
            if floor is not None:
                sim.emit("SPREAD", car.name, floor)
                self.spreads[car] += 1
                self.sent[car] = floor

    def stayer(self, mates):
        """The car that stays at a floor, among its free cars `mates` (in car order)."""
        if self.params["stays"] == "FIRST":
            return mates[0]
        return min(mates, key=lambda c: (-self.free_count[c], c.index))

    def busy(self):
        return any(self.is_sent(car) for car in self.sim.cars)

    def car_fields(self, car):
        return [self.spreads[car]]
