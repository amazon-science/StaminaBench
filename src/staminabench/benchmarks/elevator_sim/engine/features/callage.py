"""Callage: a hall call whose first passenger has waited long becomes urgent; urgent calls are assigned first, prefer
idle cars, and right after they become urgent they can be taken from a busy car."""

from ..core_names import IDLE, OPEN
from ..feature import Feature


class Callage(Feature):
    NAME = "callage"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.start = {}  # waiting passenger -> its wait time when it last began to wait
        self.fresh = []  # the calls that became urgent in the last tally step, in the order of their URGENT events
        self.urgent_events = 0
        self.moved = 0

    def on_wait(self, p):
        self.start[p] = p.wait

    def first(self, floor, direction):
        return next(p for p in self.sim.hall[floor] if p.direction() == direction and self.sim.in_call(p))

    def age(self, floor, direction):
        p = self.first(floor, direction)
        return p.wait - self.start[p]

    def urgent(self, floor, direction):
        return self.sim.call_on(floor, direction) and self.age(floor, direction) >= self.params["limit"]

    def on_step(self, step):
        if step != "TALLY":
            return
        self.fresh = [c for c in self.sim.on_calls() if self.age(*c) == self.params["limit"]]
        for floor, direction in self.fresh:
            self.sim.emit("URGENT", floor, direction)
            self.urgent_events += 1

    def call_order(self, calls):
        return sorted(calls, key=lambda c: not self.urgent(*c))

    def candidates(self, floor, direction, cars):
        if not self.urgent(floor, direction):
            return cars
        idle = [c for c in cars if c.state == IDLE]
        return idle or cars

    def before_assignment(self):
        sim = self.sim
        calls = sorted((c for c in self.fresh if c in sim.assigned and self.urgent(*c)), key=lambda c: sim.first_wno(*c))
        self.fresh = []
        for floor, direction in calls:
            old = sim.assigned[(floor, direction)]
            if old.state == IDLE or (old.state == OPEN and old.floor == floor):
                continue
            cars = [c for c in sim.cars if c.state == IDLE and sim.eligible(c, floor, direction)]
            if self.params["move"] == "NEARER":
                cars = [c for c in cars if sim.distance(c, floor) < sim.distance(old, floor)]
            new = sim.choose(floor, direction, cars) if cars else None
            if new is None:
                continue
            sim.emit("REASSIGN", floor, direction, old.name, new.name)
            self.moved += 1
            sim.unassign(floor, direction)
            sim.assign(floor, direction, new)

    def report(self):
        return [f"URGENT_CALLS {self.urgent_events} {self.moved}"]
