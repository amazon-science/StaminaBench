"""Inspection: the command INSPECT puts a car in inspection mode for a number of ticks: it takes no hall call, travels
1 tick slower per floor and stops at every floor it reaches."""

from ..feature import Feature


class Inspection(Feature):
    NAME = "inspection"
    COMMANDS = ("INSPECT",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.end_at = {}  # car -> tick at which its inspection ends, while it is in inspection mode
        self.opens = {}  # car -> OPEN events while it was in inspection mode

    def command(self, name, fields):
        car = self.sim.car_by_name.get(fields["car"])
        if car is None or car in self.end_at:
            self.sim.emit("INSPECT_FAILED", fields["car"])
            return
        self.sim.emit("INSPECT", car.name)
        self.end_at[car] = self.sim.t + int(fields["ticks"])
        if self.params["calls"] == "DROP":
            for floor, direction in self.sim.calls_of(car):
                self.sim.unassign(floor, direction)

    def on_step(self, step):
        if step == "MOTION":  # inspections end at the start of the commands step
            for car in self.sim.cars:
                if self.end_at.get(car) == self.sim.t:
                    del self.end_at[car]
                    self.sim.emit("INSPECT_END", car.name)

    def eligible(self, car, floor, direction):
        return car not in self.end_at

    def travel_ticks(self, car, ticks):
        return ticks + 1 if car in self.end_at else ticks

    def stop_reason(self, car):
        return car in self.end_at and (self.params["stops"] == "ALWAYS" or bool(car.riders))

    def on_open(self, car):
        if car in self.end_at:
            self.opens[car] = self.opens.get(car, 0) + 1

    def car_fields(self, car):
        return [self.opens.get(car, 0)]
