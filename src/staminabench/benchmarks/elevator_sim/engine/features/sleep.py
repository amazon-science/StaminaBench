"""Sleep: a car that has been idle with no work for some ticks falls asleep, and needs some ticks to wake when it
gets work."""

from ..core_names import IDLE
from ..feature import Feature


class Sleep(Feature):
    NAME = "sleep"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {car: 0 for car in sim.cars}  # car -> its sleep count
        self.sleeping = set()
        self.ready = {}  # car -> its ready tick, for a waking car
        self.asleep = {car: 0 for car in sim.cars}  # car -> ticks it counted asleep

    def is_sleeping(self, car):
        return car in self.sleeping and car.state == IDLE

    def prune(self):
        """A sleeping car that entered a state other than IDLE is awake, without a WAKE event."""
        for car in [c for c in self.sleeping if not self.is_sleeping(c)]:
            self.sleeping.discard(car)
            self.ready.pop(car, None)

    def on_step(self, step):
        self.prune()
        if step != "TALLY":
            return
        sim = self.sim
        for car in sim.cars:
            idle = car.state == IDLE and car not in self.sleeping and not sim.stops(car)
            self.count[car] = self.count[car] + 1 if idle else 0
            if self.count[car] == self.params["after"]:
                sim.emit("SLEEP", car.name)
                self.sleeping.add(car)
        for car in self.sleeping:
            self.asleep[car] += 1

    def depart_instead(self, car):
        self.prune()
        if car not in self.sleeping:
            return False
        if car in self.ready:
            if self.sim.t < self.ready[car]:
                return True
            del self.ready[car]
            self.sleeping.discard(car)
            self.sim.emit("WAKE", car.name)
            return False
        if self.sim.stops(car):
            self.ready[car] = self.sim.t + self.params["wake"]
        return True

    def candidates(self, floor, direction, cars):
        if self.params["calls"] == "ANY":
            return cars
        return [c for c in cars if not self.is_sleeping(c)] or cars

    def busy(self):
        return any(self.is_sleeping(car) for car in self.ready)

    def car_fields(self, car):
        return [self.asleep[car]]
