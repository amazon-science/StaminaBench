"""Condition variables: K waits on condition variable c and releases mutex c, N notifies one waiter, A all of them;
a notified or timed-out waiter takes mutex c again before its wait ends."""

from ..feature import Feature
from .mutex import COUNT


class Condvar(Feature):
    NAME = "condvar"
    INSTRUCTIONS = ("K", "N", "A")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.waiters = {c: [] for c in range(1, COUNT + 1)}
        self.deadlines = []  # [tick, proc, c] of the waiters, in the order in which they blocked

    def mutex(self):
        return self.sim.feature("mutex")

    def instruction(self, proc, op, arg):
        if op == "K":
            if self.mutex().holder[arg] is not proc:
                return False
            self.sim.block(proc, "COND")
            self.waiters[arg].append(proc)
            self.deadlines.append([self.sim.t + self.params["timeout"], proc, arg])
            self.mutex().release(proc, arg)
            return True
        if op == "N":
            if self.waiters[arg]:
                self.notify(proc, arg, self.next_waiter(arg))
            return False
        while self.waiters[arg]:
            self.notify(proc, arg, self.next_waiter(arg))
        return False

    def next_waiter(self, c):
        waiters = self.waiters[c]
        if self.params["notify"] == "FIFO":
            return waiters[0]
        return sorted(waiters, key=lambda p: -self.sim.rank(p))[0]

    def notify(self, proc, c, waiter):
        self.sim.emit("NOTIFY", proc.name, waiter.name)
        self.leave(waiter, c)

    def leave(self, waiter, c):
        """`waiter` leaves the wait queue of `c` and takes mutex c again, or waits for it."""
        self.waiters[c].remove(waiter)
        self.deadlines = [d for d in self.deadlines if d[1] is not waiter]
        mutex = self.mutex()
        if mutex.holder[c] is None:
            mutex.take(waiter, c)
            self.sim.wake(waiter)
        elif self.params["requeue"] == "HEAD":
            mutex.waiters[c].insert(0, waiter)
        else:
            mutex.waiters[c].append(waiter)

    def on_step(self, step):
        if step != "WAKE":
            return
        for tick, proc, c in [d for d in self.deadlines if d[0] == self.sim.t]:
            if proc in self.waiters[c]:
                self.sim.emit("COND_TIMEOUT", proc.name, c)
                self.leave(proc, c)

    def on_terminate(self, proc):
        for waiters in self.waiters.values():
            if proc in waiters:
                waiters.remove(proc)
        self.deadlines = [d for d in self.deadlines if d[1] is not proc]

    def report(self):
        return [f"COND {c} {len(self.waiters[c])}" for c in range(1, COUNT + 1)]
