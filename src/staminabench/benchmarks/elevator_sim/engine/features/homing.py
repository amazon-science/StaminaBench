"""Homing: a car that has been idle with no work for some ticks goes to the busiest floor, the floor where the most
passengers began to wait so far, unless another car is there or going there."""

from ..core_names import IDLE, MOVING
from .downpeak import at_parking_floor, in_peak, sendable
from .parking import Sending, resting


class Homing(Sending):
    NAME = "homing"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.calls = [0] * sim.n_floors  # floor -> its busy count, the CALL events at that floor
        self.count = {car: 0 for car in sim.cars}  # car -> its homing count
        self.homes = {car: 0 for car in sim.cars}  # car -> its HOME events

    def opens(self):
        return False

    def on_call_event(self, p):
        self.calls[p.floor] += 1

    def covered(self, car, floor):
        """Whether a car other than `car` is at `floor` and not moving, or has `floor` as one of its stops."""
        return any(other is not car and ((other.state != MOVING and other.floor == floor)
                                         or floor in self.sim.stops(other)) for other in self.sim.cars)

    def home_floor(self, car):
        floors = sendable(self.sim, car)
        zones = self.sim.feature("zones")
        if zones is not None:
            floors = [f for f in floors if f in zones.zone(car)]
        floors = [f for f in floors if self.calls[f] > 0]
        if self.params["full"] == "NEXT":
            floors = [f for f in floors if f == car.floor or not self.covered(car, f)]
        if not floors:
            return None
        if self.params["ties"] == "LOW":
            home = min(floors, key=lambda f: (-self.calls[f], f))
        else:
            home = min(floors, key=lambda f: (-self.calls[f], abs(f - car.floor), f))
        if home == car.floor or self.covered(car, home):
            return None
        return home

    def on_step(self, step):
        super().on_step(step)
        if step != "TALLY":
            return
        sim = self.sim
        for car in sim.cars:
            idle = car.state == IDLE and not sim.stops(car)
            self.count[car] = self.count[car] + 1 if idle else 0
            if (self.count[car] < self.params["after"] or resting(sim, car) or in_peak(sim)
                    or at_parking_floor(sim, car)):
                continue
            floor = self.home_floor(car)
            if floor is not None:
                sim.emit("HOME", car.name, floor)
                self.homes[car] += 1
                self.sent[car] = floor

    def busy(self):
        return any(self.is_sent(car) for car in self.sim.cars)

    def car_fields(self, car):
        return [self.homes[car]]
