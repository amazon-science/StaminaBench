"""Reassign: at the start of the assignment step, a hall call whose car serves it badly goes to a better car."""

from ..core_names import MOVING, beyond, opposite
from ..feature import Feature


class Reassign(Feature):
    NAME = "reassign"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.lost = {}  # car -> calls that this feature took from it

    def moving_away(self, car, floor):
        """Whether `car` moves away from `floor`: it is moving and `floor` is its floor or behind it."""
        return car.state == MOVING and (car.floor == floor or beyond(car.floor, floor, opposite(car.dir)))

    def better(self, floor, direction, old):
        """The cars that can take the call and serve it better than its car `old`, in car order; none when `old`
        serves it well enough."""
        sim = self.sim
        cars = [c for c in sim.cars if c is not old and sim.eligible(c, floor, direction)]
        mode = self.params["mode"]
        if mode == "AWAY":
            if not self.moving_away(old, floor):
                return []
            return [c for c in cars if not self.moving_away(c, floor)]
        if mode == "FAR":
            far = sim.distance(old, floor) - self.params["gap"]
            return [c for c in cars if sim.distance(c, floor) <= far]
        capacity = sim.spec["capacity"]  # FULL: the number of riders, whatever they count as
        if len(old.riders) < capacity:
            return []
        return [c for c in cars if len(c.riders) < capacity]

    def before_assignment(self):
        sim = self.sim
        calls = sorted(sim.assigned, key=lambda c: sim.first_wno(*c))
        for floor, direction in calls:
            old = sim.assigned[(floor, direction)]
            cars = self.better(floor, direction, old)
            new = sim.choose(floor, direction, cars) if cars else None
            if new is None:
                continue
            sim.emit("REASSIGN", floor, direction, old.name, new.name)
            self.lost[old] = self.lost.get(old, 0) + 1
            sim.unassign(floor, direction)
            sim.assign(floor, direction, new)

    def car_fields(self, car):
        return [self.lost.get(car, 0)]
