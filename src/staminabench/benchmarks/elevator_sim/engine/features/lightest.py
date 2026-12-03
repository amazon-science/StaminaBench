"""Lightest: the dispatch policies LIGHT (the smallest head count) and CALLS (the smallest head count plus calls);
every car sums its head counts at its ASSIGN events, whatever the policy."""

from ..feature import Feature


class Lightest(Feature):
    NAME = "lightest"
    POLICIES = ("LIGHT", "CALLS")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.heads = {}  # car -> the sum of its head counts at its ASSIGN events

    def head_count(self, car):
        """Its riders count, and with PEOPLE the riders that the passengers waiting in its calls count as."""
        sim = self.sim
        n = sim.riders_count(car)
        if self.params["count"] == "PEOPLE":
            for floor, direction in sim.calls_of(car):
                n += sum(sim.counts_as(p) for p in sim.hall[floor] if p.direction() == direction and sim.in_call(p))
        return n

    def pick(self, floor, direction, cars):
        sim = self.sim
        if sim.spec["policy"] == "LIGHT":
            return sim.best(cars, lambda c: (self.head_count(c), sim.distance(c, floor)))
        return sim.best(cars, lambda c: (self.head_count(c) + len(sim.calls_of(c)), sim.distance(c, floor)))

    def on_assign(self, floor, direction, car):
        self.heads[car] = self.heads.get(car, 0) + self.head_count(car)

    def car_fields(self, car):
        return [self.heads.get(car, 0)]
