"""Groups: a passenger with the key group=k travels with k - 1 companions; it counts as k riders for the capacity,
and a passenger who has no room either lets the passengers after it try (SKIP) or ends the boarding (BLOCK)."""

from ..feature import Feature


class Groups(Feature):
    NAME = "groups"
    CALL_KEYS = ("group",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.size = {}  # passenger -> the people of its group, companions included (1 without the key)
        self.blocked = {}  # car -> tick of the doors step whose boarding a passenger with no room ended (BLOCK)
        self.people = {}  # car -> the people who boarded it

    def on_call(self, p, fields):
        k = int(fields.get("group", 1))
        self.size[p] = k
        weights = self.sim.spec["features"].get("weights")
        if weights is not None and k > 1:
            # Weights reads the key kg after this hook (registry order), so it gets the weight of the whole group.
            kg = int(fields["kg"]) if "kg" in fields else weights["default"]
            fields["kg"] = str(min(k * kg, weights["limit"]))

    def people_of(self, p):
        return self.size[p]

    def counts_as(self, p, n):
        return min(n + self.size[p] - 1, self.sim.spec["capacity"])

    def fits(self, p, car):
        sim = self.sim
        block = self.params["mode"] == "BLOCK"
        if block and self.blocked.get(car) == sim.t:
            return False
        if sim.riders_count(car) + sim.counts_as(p) <= sim.spec["capacity"]:
            return True
        if block:
            self.blocked[car] = sim.t
        return False

    def on_board(self, p, car):
        self.people[car] = self.people.get(car, 0) + self.size[p]

    def car_fields(self, car):
        return [self.people.get(car, 0)]
