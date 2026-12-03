"""The policy MLFQ: three levels with their own time slices, demotion at expiry, a periodic boost to the top level,
and preemption by a process of a better level."""

from ..core_names import TERMINATED
from ..feature import Feature

LEVELS = 3


class Mlfq(Feature):
    NAME = "mlfq"
    POLICIES = ("MLFQ",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.level = {}  # proc -> level, 0 the top one

    def on_create(self, proc, parent):
        self.level[proc] = 0

    def order(self, ready):
        return sorted(ready, key=lambda p: self.level[p])  # stable: queue order within a level

    def slice_of(self, proc):
        return self.params["slices"][self.level[proc]]

    def victim(self, first, running):
        worst = max(running, key=lambda p: (self.level[p], p.cpu))
        return worst if self.level[first] < self.level[worst] else None

    def on_leave_cpu(self, proc, how):
        if how == "EXPIRE":
            self.level[proc] = min(LEVELS - 1, self.level[proc] + 1)

    def on_step(self, step):
        t = self.sim.t
        if step == "START" and t > 0 and t % self.params["boost"] == 0:
            for proc in self.sim.procs:
                if proc.state not in TERMINATED:
                    self.level[proc] = 0
