"""Snapshot: the command STATUS writes the state of every car and the waiting passengers, and changes nothing."""

from ..core_names import DOWN, UP
from ..feature import Feature


def names(passengers):
    return ",".join(p.name for p in passengers) or "-"


class Snapshot(Feature):
    NAME = "snapshot"
    COMMANDS = ("STATUS",)

    def riders(self, car):
        if self.params["order"] == "BOARDING":
            return car.riders
        return sorted(car.riders, key=lambda p: abs(p.dest - car.floor))  # stable: boarding order among equals

    def calls(self, car):
        calls = sorted(self.sim.calls_of(car), key=lambda c: (c[0], c[1] != UP))
        return ",".join(f"{floor}{direction[0]}" for floor, direction in calls) or "-"

    def command(self, name, fields):
        sim = self.sim
        weights = sim.feature("weights")
        for car in sim.cars:
            parts = ["STATUS", car.name, car.state, car.floor, car.dir, names(self.riders(car)), self.calls(car)]
            if weights is not None:
                parts.append(weights.load(car))
            sim.emit(*parts)
        for floor in range(sim.n_floors):
            if self.params["waiting"] == "FLOOR":
                if sim.hall[floor]:
                    sim.emit("WAITING", floor, names(sim.hall[floor]))
                continue
            for direction in (UP, DOWN):
                line = [p for p in sim.hall[floor] if p.direction() == direction]
                if line:
                    car = sim.assigned.get((floor, direction))
                    sim.emit("WAITING", floor, direction, "-" if car is None else car.name, names(line))
