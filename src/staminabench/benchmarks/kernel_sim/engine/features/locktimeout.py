"""Lock timeouts: a process that blocks on an L instruction waits at most `timeout` ticks for the mutex; then it leaves
the wait queue in the wakeup step, and its wait ends without the mutex."""

from ..feature import Feature


class Locktimeout(Feature):
    NAME = "locktimeout"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.waits = []  # [tick of the timeout, proc, mutex] of the waits that began with an L, in block order
        self.timeouts = {}  # proc -> number of its timeouts

    def drop(self, proc):
        self.waits = [w for w in self.waits if w[1] is not proc]

    def on_block(self, proc):
        """A process that blocks while it is in the wait queue of a mutex blocked on an L instruction: the mutex
        feature puts it in the queue before it blocks. Every other block, such as that of a K, ends the old wait."""
        self.drop(proc)
        m = self.sim.feature("mutex").waiting_for(proc)
        if m is not None:
            self.waits.append([self.sim.t + self.params["timeout"], proc, m])

    def on_step(self, step):
        if step != "WAKE":
            return
        mutex = self.sim.feature("mutex")
        due = [w for w in self.waits if w[0] == self.sim.t]
        self.waits = [w for w in self.waits if w[0] != self.sim.t]
        for _, proc, m in due:
            if proc not in mutex.waiters[m]:  # it took the mutex, or it terminated
                continue
            self.sim.emit("TIMEOUT", proc.name, m)
            mutex.waiters[m].remove(proc)
            self.timeouts[proc] = self.timeouts.get(proc, 0) + 1
            self.sim.wake(proc)

    def on_terminate(self, proc):
        self.drop(proc)

    def proc_fields(self, proc):
        return (self.timeouts.get(proc, 0),)
