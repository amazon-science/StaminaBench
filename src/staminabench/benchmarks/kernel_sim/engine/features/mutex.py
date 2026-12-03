"""Mutexes: the instructions L and U, wait queues, and the release of held mutexes at termination."""

from ..feature import Feature

COUNT = 3


class Mutex(Feature):
    NAME = "mutex"
    INSTRUCTIONS = ("L", "U")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.holder = {m: None for m in range(1, COUNT + 1)}
        self.waiters = {m: [] for m in range(1, COUNT + 1)}

    def instruction(self, proc, op, arg):
        if op == "L":
            if self.holder[arg] is None:
                self.take(proc, arg)
                return False
            self.waiters[arg].append(proc)  # before the block, so that the features' on_block sees the queue it joined
            self.sim.block(proc, "MUTEX")
            return True
        if self.holder[arg] is proc:
            self.release(proc, arg)
        return False

    def take(self, proc, m):
        self.holder[m] = proc
        self.sim.emit("LOCK", proc.name, m)

    def next_holder(self, m):
        waiters = self.waiters[m]
        if self.params["handoff"] == "FIFO":
            return waiters[0]
        return sorted(waiters, key=lambda p: -self.sim.rank(p))[0]

    def release(self, proc, m):
        self.sim.emit("UNLOCK", proc.name, m)
        self.holder[m] = None
        if self.waiters[m]:
            nxt = self.next_holder(m)
            self.waiters[m].remove(nxt)
            self.take(nxt, m)
            self.sim.wake(nxt)

    def held_by(self, proc):
        return [m for m, holder in self.holder.items() if holder is proc]

    def waiting_for(self, proc):
        """The mutex whose wait queue holds `proc`, or None."""
        return next((m for m, waiters in self.waiters.items() if proc in waiters), None)

    def on_terminate(self, proc):
        for waiters in self.waiters.values():
            if proc in waiters:
                waiters.remove(proc)
        for m in self.held_by(proc):
            self.release(proc, m)

    def report(self):
        return [f"MUTEX {m} {'-' if h is None else h.name} {len(self.waiters[m])}" for m, h in self.holder.items()]
