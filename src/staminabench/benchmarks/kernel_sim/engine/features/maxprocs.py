"""Process limit: at most so many processes are admitted at once; a new process beyond the limit is held."""

from ..core_names import TERMINATED
from ..feature import Feature

HELD = "HELD"


class Maxprocs(Feature):
    NAME = "maxprocs"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.admitted = []  # the processes the limit let through, also those that terminated since
        self.queue = []  # the processes in the state HELD, in queue order
        self.held_time = {}  # proc -> ticks in the state HELD

    def count(self):
        return sum(1 for p in self.admitted if p.state not in TERMINATED)

    def hold_arrival(self, proc):
        if self.count() >= self.params["limit"] or any(p.state == HELD for p in self.queue):
            self.sim.emit("HOLD", proc.name)
            proc.state = HELD
            self.queue.append(proc)
            return True
        self.admitted.append(proc)
        return False

    def next_held(self):
        if self.params["pick"] == "FIFO":
            return self.queue[0]
        return sorted(self.queue, key=lambda p: -self.sim.rank(p))[0]  # stable: queue order among ties

    def on_terminate(self, proc):
        # The hold queue holds the processes in the state HELD: a held process leaves it when it terminates, also
        # when the clean-up of its termination has not reached this step yet, because the termination of `proc` is
        # nested in it.
        self.queue = [p for p in self.queue if p.state not in TERMINATED]
        while self.queue and self.count() < self.params["limit"]:
            nxt = self.next_held()
            self.queue.remove(nxt)
            self.admitted.append(nxt)
            self.sim.emit("ADMIT", nxt.name)
            self.sim.admit(nxt, "ARRIVE" if nxt.parent is None else "FORK", after=self)

    def on_step(self, step):
        if step == "RUN":
            for proc in self.queue:
                self.held_time[proc] = self.held_time.get(proc, 0) + 1

    def proc_fields(self, proc):
        return (self.held_time.get(proc, 0),)
