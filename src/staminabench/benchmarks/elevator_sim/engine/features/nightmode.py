"""Night mode: when no CALL command has come for some ticks, only the duty car takes hall calls, and the other cars
rest at their floor once they are idle with no work; the next CALL command ends the night."""

from ..core_names import IDLE
from ..feature import Feature


class Nightmode(Feature):
    NAME = "nightmode"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.night = False
        self.duty = None  # the duty car of the night, during a night
        self.resting = set()
        self.last_call = 0  # tick of the last CALL command
        self.rested = {car: 0 for car in sim.cars}  # car -> ticks of rest it counted

    def is_resting(self, car):
        return car in self.resting and car.state == IDLE

    def on_call(self, p, fields):
        self.last_call = self.sim.t

    def duty_car(self):
        if self.params["duty"] == "A":
            return self.sim.cars[0]
        return min(self.sim.cars, key=lambda c: (c.floor, c.index))

    def on_step(self, step):
        self.resting = {car for car in self.resting if self.is_resting(car)}
        if step != "TALLY":
            return
        sim = self.sim
        if self.night and self.last_call == sim.t:
            self.night = False
            self.duty = None
            self.resting.clear()
            sim.emit("DAY")
        elif not self.night and sim.t - self.last_call >= self.params["quiet"]:
            self.night = True
            self.duty = self.duty_car()
            if self.params["calls"] == "MOVE":
                for (floor, direction), car in list(sim.assigned.items()):
                    if car is not self.duty:
                        sim.unassign(floor, direction)
        if self.night:
            for car in sim.cars:
                if car is not self.duty and car.state == IDLE and not sim.stops(car) and car not in self.resting:
                    sim.emit("NIGHT", car.name)
                    self.resting.add(car)
        for car in self.resting:
            self.rested[car] += 1

    def eligible(self, car, floor, direction):
        """During a night, a car other than the duty car can take a call only when the duty car cannot."""
        if not self.night or car is self.duty:
            return True
        return not all(f.eligible(self.duty, floor, direction) for f in self.sim.features if f is not self)

    def on_assign(self, floor, direction, car):
        self.resting.discard(car)

    def car_fields(self, car):
        return [self.rested[car]]
