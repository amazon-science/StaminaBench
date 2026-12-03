"""Priority: the hall calls of the priority floors are assigned first, can go to the nearest car whatever the policy,
and can keep their cars free of other calls."""

from ..feature import Feature


class Priority(Feature):
    NAME = "priority"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        top = sim.n_floors - 1
        self.floors = (0,) if params["floors"] == "LOBBY" else (0, top)
        self.assigned = 0  # priority calls assigned (ASSIGN events of priority calls)

    def is_priority(self, floor):
        return floor in self.floors

    def call_order(self, calls):
        return sorted(calls, key=lambda c: not self.is_priority(c[0]))

    def has_priority_call(self, car):
        return any(self.is_priority(f) for f, _ in self.sim.calls_of(car))

    def candidates(self, floor, direction, cars):
        if self.params["others"] == "ANY" or self.is_priority(floor):
            return cars
        free = [c for c in cars if not self.has_priority_call(c)]
        return free or cars

    def pick_instead(self, floor, direction, cars):
        if self.params["pick"] == "NEAREST" and self.is_priority(floor):
            return self.sim.best(cars, lambda c: self.sim.distance(c, floor))
        return None

    def on_assign(self, floor, direction, car):
        if self.is_priority(floor):
            self.assigned += 1

    def report(self):
        return [f"PRIORITY {self.assigned}"]
