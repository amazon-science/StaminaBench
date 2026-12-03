"""Fixtures: the steps F and R, wait queues per fixture type, and the return of held fixtures at termination."""

from ..feature import Feature

TYPES = (1, 2)


class Fixtures(Feature):
    NAME = "fixtures"
    STEPS = ("F", "R")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.free = {k: params["counts"][k - 1] for k in TYPES}
        self.waiters = {k: [] for k in TYPES}
        self.held = {}  # job -> set of types

    def holds(self, job, k):
        return k in self.held.get(job, ())

    def step(self, job, op, arg):
        if op == "F":
            if self.free[arg] > 0:
                self.free[arg] -= 1
                self.take(job, arg)
                return False
            self.waiters[arg].append(job)  # before the wait, so that the features' on_wait sees the queue it joined
            self.sim.wait(job, "FIXTURE")
            return True
        if self.holds(job, arg):
            self.give_back(job, arg)
        return False

    def take(self, job, k):
        self.held.setdefault(job, set()).add(k)
        self.sim.emit("TAKE", job.name, k)

    def next_taker(self, k):
        waiters = self.waiters[k]
        if self.params["handoff"] == "FIFO":
            return waiters[0]
        return sorted(waiters, key=lambda j: -self.sim.rank(j))[0]

    def give_back(self, job, k):
        self.sim.emit("RETURN", job.name, k)
        self.held[job].discard(k)
        if self.waiters[k]:
            nxt = self.next_taker(k)
            self.waiters[k].remove(nxt)
            self.take(nxt, k)
            self.sim.wake(nxt)
        else:
            self.free[k] += 1

    def waiting_for(self, job):
        """The fixture type whose wait queue holds `job`, or None."""
        return next((k for k, waiters in self.waiters.items() if job in waiters), None)

    def on_terminate(self, job):
        for waiters in self.waiters.values():
            if job in waiters:
                waiters.remove(job)
        for k in sorted(self.held.get(job, ())):
            self.give_back(job, k)

    def report(self):
        return [f"FIXTURE {k} {self.free[k]} {len(self.waiters[k])}" for k in TYPES]
