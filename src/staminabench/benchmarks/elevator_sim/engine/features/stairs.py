"""Stairs: a waiting passenger with a short trip takes the stairs when it has waited long enough at its floor."""

from ..core_names import DONE, DOWN, WAITING
from ..feature import Feature

WALKING = "WALKING"


class Stairs(Feature):
    NAME = "stairs"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {}  # waiting passenger -> its wait at its floor: tally steps since it last began to wait
        self.arrival = {}  # walking passenger -> tick at which it arrives
        self.walked = {}  # passenger -> floors it walked

    def on_wait(self, p):
        self.count[p] = 0

    def trip(self, p):
        return abs(p.dest - p.floor)

    def may_walk(self, p):
        return self.trip(p) <= self.params["reach"] and (self.params["trips"] == "ALL" or p.direction() == DOWN)

    def walk_ticks(self, p):
        per = self.params["per"] if p.direction() == DOWN else self.params["per"] + 1
        return per * self.trip(p)

    def walk(self, p):
        self.sim.emit("WALK", p.name, p.floor)
        self.arrival[p] = self.sim.t + self.walk_ticks(p)
        self.walked[p] = self.walked.get(p, 0) + self.trip(p)
        self.sim.leave_hall(p)
        p.state = WALKING

    def arrive(self, p):
        del self.arrival[p]
        self.sim.emit("ARRIVE", p.name, p.dest)
        p.state = None
        if not any(f.arrive_instead(p, p.dest) for f in self.sim.features):
            self.sim.terminate(p, DONE)

    def on_step(self, step):
        if step == "MOTION":
            for p in self.sim.passengers:
                if p.state == WALKING and self.arrival[p] == self.sim.t:
                    self.arrive(p)
        elif step == "TALLY":  # after the give-ups of patience, which comes first in the registry
            waiting = sorted((p for p in self.sim.passengers if p.state == WAITING), key=lambda p: p.wno)
            for p in waiting:
                self.count[p] += 1
            for p in waiting:
                if self.count[p] >= self.params["after"] and self.may_walk(p):
                    self.walk(p)

    def passenger_fields(self, p):
        return [self.walked.get(p, 0)]
