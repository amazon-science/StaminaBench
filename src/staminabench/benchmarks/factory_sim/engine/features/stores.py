"""Stores: the steps O (put a component) and N (take one), two stores with capacities and initial stocks, wait queues
of putters and takers, and hand-overs between them."""

from ..feature import Feature

STORES = (1, 2)
NO_MAKER = "-"


class Stores(Feature):
    NAME = "stores"
    STEPS = ("O", "N")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.items = {s: [NO_MAKER] * params["stocks"][s - 1] for s in STORES}  # makers, oldest first
        self.putters = {s: [] for s in STORES}
        self.takers = {s: [] for s in STORES}

    def step(self, job, op, s):
        if op == "O":
            return self.put(job, s)
        return self.take(job, s)

    def next_of(self, waiters):
        """The next job of a wait queue, which leaves it."""
        if self.params["order"] == "FIFO":
            job = waiters[0]
        else:
            job = sorted(waiters, key=lambda j: -self.sim.rank(j))[0]
        waiters.remove(job)
        return job

    def put(self, job, s):
        if self.takers[s]:
            taker = self.next_of(self.takers[s])
            self.sim.emit("PUT", job.name, s)
            self.sim.emit("GOT", taker.name, s, job.name)
            self.sim.wake(taker)
            return False
        if len(self.items[s]) < self.params["capacities"][s - 1]:
            self.sim.emit("PUT", job.name, s)
            self.items[s].append(job.name)
            return False
        self.putters[s].append(job)
        self.sim.wait(job, "FULL")
        return True

    def take(self, job, s):
        if not self.items[s]:
            self.takers[s].append(job)
            self.sim.wait(job, "EMPTY")
            return True
        maker = self.items[s].pop(0 if self.params["pick"] == "OLDEST" else -1)
        self.sim.emit("GOT", job.name, s, maker)
        if self.putters[s]:
            putter = self.next_of(self.putters[s])
            self.sim.emit("PUT", putter.name, s)
            self.items[s].append(putter.name)
            self.sim.wake(putter)
        return False

    def on_terminate(self, job):
        for queues in (self.putters, self.takers):
            for waiters in queues.values():
                if job in waiters:
                    waiters.remove(job)

    def report(self):
        return [f"STORE {s} {len(self.items[s])} {len(self.putters[s])} {len(self.takers[s])}" for s in STORES]
