"""Independent service: the command INDEP toggles a car between group service and independent service, in which it
takes no hall call, stops only for its riders and, when empty, waits at its floor with its door open."""

from ..core_names import NONE
from ..feature import Feature
from .fire import leaving_service


class Independent(Feature):
    NAME = "independent"
    COMMANDS = ("INDEP",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.cars = set()  # the cars in independent service
        self.boarded = {}  # car -> BOARD events while it was in independent service

    def command(self, name, fields):
        car = self.sim.car_by_name.get(fields["car"])
        if car is None:
            self.sim.emit("INDEP_FAILED", fields["car"])
        elif car in self.cars:
            self.cars.discard(car)
            self.sim.emit("INDEP", car.name, "OFF")
        else:
            self.cars.add(car)
            self.sim.emit("INDEP", car.name, "ON")
            for floor, direction in self.sim.calls_of(car):
                self.sim.unassign(floor, direction)

    def applies(self, car):
        """Whether the rules of independent service act on `car`: it is in independent service, and it is not going
        out of service, under recall or due for maintenance."""
        if car not in self.cars or leaving_service(self.sim, car):
            return False
        fire, maintenance = self.sim.feature("fire"), self.sim.feature("maintenance")
        return not (fire is not None and fire.recalled(car)) and not (maintenance is not None and car in maintenance.due)

    def eligible(self, car, floor, direction):
        return car not in self.cars

    def passes(self, car):
        return self.applies(car) and all(p.dest != car.floor for p in car.riders)

    def depart_instead(self, car):
        if self.applies(car) and not car.riders:
            self.sim.open(car)
            return True
        return False

    def open_direction(self, car, direction):
        return NONE if self.applies(car) and not car.riders else direction

    def hold_door(self, car):
        if self.applies(car) and not car.riders:
            car.left = 1
            return True
        return False

    def fits(self, p, car):
        return not (self.params["board"] == "ONE" and self.applies(car) and car.riders)

    def on_board(self, p, car):
        if car in self.cars:
            self.boarded[car] = self.boarded.get(car, 0) + 1

    def car_fields(self, car):
        return [self.boarded.get(car, 0)]
