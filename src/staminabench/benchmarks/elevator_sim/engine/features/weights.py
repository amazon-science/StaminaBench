"""Weights: passengers have weights, and a car has a load limit besides its capacity."""

from ..feature import Feature


class Weights(Feature):
    NAME = "weights"
    CALL_KEYS = ("kg",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.kg = {}  # passenger -> weight
        self.peak = {}  # car -> the largest load it had
        self.stopped = {}  # car -> tick of the doors step in which a passenger did not fit (mode STOP)

    def on_call(self, p, fields):
        self.kg[p] = int(fields["kg"]) if "kg" in fields else self.params["default"]

    def load(self, car):
        return sum(self.kg[p] for p in car.riders)

    def fits(self, p, car):
        if self.params["mode"] == "STOP" and self.stopped.get(car) == self.sim.t:
            return False
        if self.load(car) + self.kg[p] <= self.params["limit"]:
            return True
        if self.params["mode"] == "STOP":
            self.stopped[car] = self.sim.t
        return False

    def on_board(self, p, car):
        self.peak[car] = max(self.peak.get(car, 0), self.load(car))

    def car_fields(self, car):
        return [self.load(car), self.peak.get(car, 0)]
