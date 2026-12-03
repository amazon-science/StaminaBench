"""Power: the command POWER starts a power outage of a number of ticks, in which one car runs on emergency power and
the other cars freeze where they are."""

from ..core_names import IDLE, MOVING, OPEN
from ..feature import Feature
from .doortime import CLOSING, OPENING

FROZEN = "FROZEN"
FREEZES = (IDLE, MOVING, OPEN, OPENING, CLOSING)  # the states of a car that freezes during an outage


class Power(Feature):
    NAME = "power"
    COMMANDS = ("POWER",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.end = None  # the tick at which power comes back, during an outage
        self.emergency = None  # the car on emergency power, during an outage
        self.was = {}  # frozen car -> the state it had when it froze
        self.frozen_ticks = {}  # car -> ticks at whose tally step it was frozen

    def command(self, name, fields):
        if self.end is not None:  # a POWER command during an outage does nothing
            return
        self.end = self.sim.t + int(fields["ticks"])
        cars = self.sim.cars
        self.emergency = cars[0] if self.params["car"] == "A" else max(
            cars, key=lambda c: (len(c.riders), -c.index))
        self.sim.emit("POWER_OFF", self.emergency.name)
        if self.params["calls"] == "DROP":
            for (floor, direction), car in list(self.sim.assigned.items()):
                if car is not self.emergency:
                    self.sim.unassign(floor, direction)
        self.freeze()

    def freeze(self):
        for car in self.sim.cars:
            if car is not self.emergency and car.state in FREEZES:
                self.was[car] = car.state
                car.state = FROZEN  # no step acts on it: its ticks to the next floor or its open ticks stay

    def on_step(self, step):
        if step == "MOTION" and self.end is not None:  # at the start of the commands step, after the other cars
            if self.end == self.sim.t:
                self.power_on()
            else:
                self.freeze()  # the cars that came back, were repaired or ended their maintenance at this tick
        elif step == "TALLY":
            for car in self.was:
                self.frozen_ticks[car] = self.frozen_ticks.get(car, 0) + 1

    def power_on(self):
        self.end = self.emergency = None
        self.sim.emit("POWER_ON")
        service = self.sim.feature("service")
        for car in self.sim.cars:
            if car in self.was:
                car.state = self.was.pop(car)
                if service is not None and car in service.pending:
                    self.resume_service(service, car)

    def resume_service(self, service, car):
        """A car that is going out of service gets back its state: the rules of a SERVICE command for that state."""
        if car.state == IDLE and not car.riders:
            service.go_out(car, service.pending[car])
        elif service.params["mode"] == "NOW":
            if car.state in (OPENING, CLOSING):  # its door is open at once, as Doortime says for a SERVICE command
                del self.sim.feature("doortime").left[car]
                car.state = OPEN
            if car.state == IDLE:
                service.forced.add(car)
                self.sim.open(car)
            elif car.state == OPEN:
                for p in list(car.riders):
                    self.sim.alight(p, car)
                self.sim.close(car)
            else:
                service.forced.add(car)

    def eligible(self, car, floor, direction):
        return self.end is None or car is self.emergency

    def car_fields(self, car):
        return [self.frozen_ticks.get(car, 0)]
