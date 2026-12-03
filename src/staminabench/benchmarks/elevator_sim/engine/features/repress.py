"""Repress: a waiting passenger whose wait at its floor reaches `after` ticks presses the button again; its hall call
loses its car and is taken first in the next assignment step, by the policy or by the nearest car."""

from ..core_names import WAITING
from ..feature import Feature


class Repress(Feature):
    NAME = "repress"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {}  # passenger -> its press count at the floor where it waits
        self.presses = {}  # passenger -> its REPRESS events
        self.pressed = []  # the pressed calls (floor, direction), until the end of the next assignment step

    def on_wait(self, p):
        self.count[p] = 0

    def presses_now(self, p):
        after, count = self.params["after"], self.count[p]
        return count == after or (self.params["repeat"] == "EVERY" and count % after == 0)

    def on_step(self, step):
        sim = self.sim
        if step == "ASSIGNMENT":
            self.pressed = []
        if step != "TALLY":
            return
        waiting = sorted((p for p in sim.passengers if p.state == WAITING), key=lambda p: p.wno)
        for p in waiting:
            self.count[p] += 1
        for p in waiting:
            if not self.presses_now(p):
                continue
            sim.emit("REPRESS", p.name, p.floor)
            self.presses[p] = self.presses.get(p, 0) + 1
            call = (p.floor, p.direction())
            if call in sim.assigned:
                sim.unassign(*call)
            if call not in self.pressed:
                self.pressed.append(call)

    def call_order(self, calls):
        return [c for c in calls if c in self.pressed] + [c for c in calls if c not in self.pressed]

    def candidates(self, floor, direction, cars):
        if cars and self.params["assign"] == "NEAREST" and (floor, direction) in self.pressed:
            return [self.sim.best(cars, lambda c: self.sim.distance(c, floor))]
        return cars

    def passenger_fields(self, p):
        return [self.presses.get(p, 0)]
