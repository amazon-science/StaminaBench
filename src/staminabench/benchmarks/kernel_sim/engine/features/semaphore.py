"""Semaphores: the instructions P and V, counts of free units, wait queues, and the units a process holds."""

from ..feature import Feature

COUNT = 3


class Semaphore(Feature):
    NAME = "semaphore"
    INSTRUCTIONS = ("P", "V")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {s: params["counts"][s - 1] for s in range(1, COUNT + 1)}
        self.waiters = {s: [] for s in range(1, COUNT + 1)}
        self.held = {}  # proc -> {semaphore: units it holds}

    def instruction(self, proc, op, arg):
        if op == "P":
            if self.count[arg] > 0:
                self.count[arg] -= 1
                self.take(proc, arg)
                return False
            self.sim.block(proc, "SEM")
            self.waiters[arg].append(proc)
            return True
        held = self.held.get(proc, {})
        if held.get(arg, 0) > 0:
            held[arg] -= 1
        self.give(proc, arg)
        return False

    def take(self, proc, s):
        held = self.held.setdefault(proc, {})
        held[s] = held.get(s, 0) + 1
        self.sim.emit("SEM_DOWN", proc.name, s)

    def next_waiter(self, s):
        waiters = self.waiters[s]
        if self.params["wake"] == "FIFO":
            return waiters[0]
        return sorted(waiters, key=lambda p: -self.sim.rank(p))[0]

    def give(self, proc, s):
        """`proc` gives a unit to semaphore `s`: a waiter takes it, or the count grows."""
        self.sim.emit("SEM_UP", proc.name, s)
        if not self.waiters[s]:
            self.count[s] += 1
            return
        nxt = self.next_waiter(s)
        self.waiters[s].remove(nxt)
        self.take(nxt, s)
        self.sim.wake(nxt)

    def on_terminate(self, proc):
        for waiters in self.waiters.values():
            if proc in waiters:
                waiters.remove(proc)
        held = self.held.pop(proc, {})
        if not self.params["undo"]:
            return
        for s in sorted(held):
            for _ in range(held[s]):
                self.give(proc, s)

    def report(self):
        return [f"SEM {s} {self.count[s]} {','.join(w.name for w in self.waiters[s]) or '-'}"
                for s in range(1, COUNT + 1)]
