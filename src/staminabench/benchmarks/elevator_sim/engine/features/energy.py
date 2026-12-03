"""Energy: departures and floors cost energy units; an idle car does not depart while the recent energy of the group
(or of the car) is over a budget."""

from ..core_names import DOWN, NONE, UP
from ..feature import Feature


class Energy(Feature):
    NAME = "energy"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.used = []  # (tick, car, units), in the order of use
        self.ecos = 0

    def spend(self, car, units):
        self.used.append((self.sim.t, car, units))

    def on_depart(self, car):
        self.spend(car, self.params["start"])

    def on_reach(self, car):
        self.spend(car, 1)

    def recent(self, car):
        since = self.sim.t - self.params["window"]
        group = self.params["scope"] == "GROUP"
        return sum(u for t, c, u in self.used if t > since and (group or c is car))

    def would_depart(self, car):
        """Whether the core's choice of the departure step makes `car` depart."""
        sim, floor, d = self.sim, car.floor, car.dir
        if d != NONE and sim.work_beyond(car, floor, d):
            return True
        if any(sim.assigned.get((floor, direction)) is car for direction in (UP, DOWN)):
            return False
        return bool(sim.stops(car) - {floor})

    def depart_instead(self, car):
        if self.params["hold"] == "EMPTY" and car.riders:
            return False
        if not self.would_depart(car) or self.recent(car) <= self.params["budget"]:
            return False
        self.sim.emit("ECO", car.name, car.floor)
        self.ecos += 1
        return True

    def car_fields(self, car):
        return [sum(u for _, c, u in self.used if c is car)]

    def report(self):
        return [f"ENERGY {sum(u for _, _, u in self.used)} {self.ecos}"]
