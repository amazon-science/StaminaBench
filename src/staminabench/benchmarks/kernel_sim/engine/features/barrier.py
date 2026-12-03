"""Barriers: B waits at a barrier until as many processes as its size have arrived, or until the wait times out."""

from ..feature import Feature

COUNT = 2


class Barrier(Feature):
    NAME = "barrier"
    INSTRUCTIONS = ("B",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.waiting = {b: [] for b in range(1, COUNT + 1)}  # in the order of arrival
        self.deadlines = []  # [tick, proc, barrier] of the waiting processes, in the order in which they blocked
        self.opened = {b: 0 for b in range(1, COUNT + 1)}

    def instruction(self, proc, op, arg):
        if len(self.waiting[arg]) + 1 < self.params["sizes"][arg - 1]:
            self.sim.block(proc, "BARRIER")
            self.waiting[arg].append(proc)
            self.deadlines.append([self.sim.t + self.params["timeout"], proc, arg])
            return True
        self.sim.emit("BARRIER_OPEN", proc.name, arg)
        self.opened[arg] += 1
        released = self.waiting[arg]
        if self.params["order"] == "URGENCY":
            released = sorted(released, key=lambda p: -self.sim.rank(p))
        self.waiting[arg] = []
        self.deadlines = [d for d in self.deadlines if d[2] != arg]
        for p in released:
            self.sim.wake(p)
        return False

    def on_step(self, step):
        if step != "WAKE":
            return
        for tick, proc, b in [d for d in self.deadlines if d[0] == self.sim.t]:
            if proc in self.waiting[b]:
                self.sim.emit("BARRIER_TIMEOUT", proc.name, b)
                self.waiting[b].remove(proc)
                self.deadlines = [d for d in self.deadlines if d[1] is not proc]
                self.sim.wake(proc)

    def on_terminate(self, proc):
        for waiting in self.waiting.values():
            if proc in waiting:
                waiting.remove(proc)
        self.deadlines = [d for d in self.deadlines if d[1] is not proc]

    def report(self):
        return [f"BARRIER {b} {len(self.waiting[b])} {self.opened[b]}" for b in range(1, COUNT + 1)]
