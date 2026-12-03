"""Parking: a car that has been idle with no work for some ticks goes to its parking floor.

The module also holds what the features of idle cars share: `Sending`, the base of the features that send an idle
car to a floor (parking, uppeak), and the checks on the states of the service and night mode features.
"""

from ..core_names import IDLE, NONE
from ..feature import Feature


def taken_out(sim, car):
    """Whether a SERVICE command has taken `car` out of service: it is going out of service or it is out."""
    service = sim.feature("service")
    return service is not None and (car in service.pending or car in service.back_at)


def resting(sim, car):
    """Whether `car` rests for the night (see engine/features/nightmode.py)."""
    night = sim.feature("nightmode")
    return night is not None and night.is_resting(car)


class Sending(Feature):
    """A feature that sends idle cars to a floor: the floor is a stop of the car until the car reaches it, a hall
    call is assigned to it, a passenger boards it or a SERVICE command takes it out of service. `opens`: whether a
    car that reaches the floor stops and opens there."""

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.sent = {}  # car -> the floor it is sent to
        self.arrived = set()  # cars that reached the floor they were sent to in this motion step

    def opens(self):
        raise NotImplementedError

    def is_sent(self, car):
        return car in self.sent and not taken_out(self.sim, car)

    def prune(self):
        for car in [c for c in self.sent if not self.is_sent(c)]:
            del self.sent[car]

    def targets(self, car):
        return (self.sent[car],) if self.is_sent(car) else ()

    def on_assign(self, floor, direction, car):
        self.sent.pop(car, None)

    def on_board(self, p, car):
        self.sent.pop(car, None)

    def on_reach(self, car):
        if self.is_sent(car) and self.sent[car] == car.floor:
            del self.sent[car]
            self.arrived.add(car)

    def stop_reason(self, car):
        return self.opens() and car in self.arrived

    def on_step(self, step):
        self.prune()
        if step == "MOTION":
            self.arrived.clear()


class Parking(Sending):
    NAME = "parking"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {car: 0 for car in sim.cars}  # car -> its parking count
        self.parks = {car: 0 for car in sim.cars}  # car -> its PARK events

    def opens(self):
        return self.params["arrive"] == "OPEN"

    def parking_floor(self, car):
        if self.params["floors"] == "LOBBY":
            return 0
        return car.index * self.sim.n_floors // len(self.sim.cars)

    def on_step(self, step):
        super().on_step(step)
        if step != "TALLY":
            return
        sim = self.sim
        for car in sim.cars:
            idle = car.state == IDLE and car.dir == NONE and not sim.stops(car)
            self.count[car] = self.count[car] + 1 if idle else 0
            floor = self.parking_floor(car)
            if self.count[car] >= self.params["after"] and floor != car.floor and not resting(sim, car):
                sim.emit("PARK", car.name, floor)
                self.parks[car] += 1
                self.sent[car] = floor

    def busy(self):
        return any(self.is_sent(car) for car in self.sim.cars)

    def car_fields(self, car):
        return [self.parks[car]]
