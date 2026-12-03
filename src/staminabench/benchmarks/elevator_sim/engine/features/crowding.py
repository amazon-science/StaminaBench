"""Crowding: a floor whose waiting line holds many passengers is crowded, checked at the end of the commands step;
its calls are assigned first, and a car that opens there gets 1 more open tick (TICK) or its calls go to the car
with the most room (ROOM)."""

from ..feature import Feature


class Crowding(Feature):
    NAME = "crowding"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.crowded = set()  # the crowded floors
        self.events = 0  # CROWDED events
        self.ticks = 0  # floors crowded at the tally steps, summed over the ticks

    def on_step(self, step):
        sim = self.sim
        if step == "COMMANDS":
            for floor in range(sim.n_floors):
                many = len(sim.hall[floor]) >= self.params["crowd"]
                if many and floor not in self.crowded:
                    self.crowded.add(floor)
                    self.events += 1
                    sim.emit("CROWDED", floor)
                elif not many and floor in self.crowded:
                    self.crowded.discard(floor)
                    sim.emit("CLEARED", floor)
        elif step == "TALLY":
            self.ticks += len(self.crowded)

    def call_order(self, calls):
        return sorted(calls, key=lambda c: c[0] not in self.crowded)

    def pick_instead(self, floor, direction, cars):
        sim = self.sim
        if self.params["mode"] != "ROOM" or floor not in self.crowded:
            return None
        repress = sim.feature("repress")
        if repress is not None and repress.params["assign"] == "NEAREST" and (floor, direction) in repress.pressed:
            return None  # the rule of Repress gives the car, and the policy counts it
        return sim.best(cars, lambda c: (sim.riders_count(c), sim.distance(c, floor)))

    def dwell_ticks(self, car, ticks):
        if self.params["mode"] == "TICK" and car.floor in self.crowded:
            return ticks + 1
        return ticks

    def report(self):
        return [f"CROWDING {self.events} {self.ticks}"]
