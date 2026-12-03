"""Fussy: a passenger with the key fussy=1 refuses a car that has `crowd` riders or more; its call loses the car at
once (DROP) or when the car closes its door (KEEP), and a car that is too full for fussy passengers cannot take a call
whose passengers are all fussy, so that it never comes back for them."""

from ..feature import Feature


class Fussy(Feature):
    NAME = "fussy"
    CALL_KEYS = ("fussy",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.fussy = set()
        self.refusals = {}  # passenger -> its REFUSE events
        self.refused = {}  # car -> calls assigned to it whose passenger refused it since its last OPEN event (KEEP)

    def on_call(self, p, fields):
        if fields.get("fussy") == "1":
            self.fussy.add(p)

    def too_full(self, car):
        return self.sim.riders_count(car) >= self.params["crowd"]

    def fits(self, p, car):
        """Asked after the other features' fits (registry order): `p` would board `car` by every other rule."""
        if p not in self.fussy or not self.too_full(car):
            return True
        sim = self.sim
        sim.emit("REFUSE", p.name, car.name)
        self.refusals[p] = self.refusals.get(p, 0) + 1
        call = (p.floor, p.direction())
        if sim.assigned.get(call) is car:
            if self.params["call"] == "DROP":
                sim.unassign(*call)
            else:
                self.refused.setdefault(car, set()).add(call)
        return False

    def on_open(self, car):
        self.refused.pop(car, None)

    def on_close(self, car):
        for call in sorted(self.refused.pop(car, ())):
            if self.sim.assigned.get(call) is car:
                self.sim.unassign(*call)

    def fussy_call(self, floor, direction):
        sim = self.sim
        return all(p in self.fussy for p in sim.hall[floor] if p.direction() == direction and sim.in_call(p))

    def eligible(self, car, floor, direction):
        return not (self.too_full(car) and self.fussy_call(floor, direction))

    def passenger_fields(self, p):
        return [self.refusals.get(p, 0)]
