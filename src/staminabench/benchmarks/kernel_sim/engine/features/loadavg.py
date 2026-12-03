"""Load average: every `period` ticks, at the end of the run step, the number of ready and running processes (and,
by a parameter, blocked ones) and an integer moving average of it."""

from ..core_names import BLOCKED, READY, RUNNING
from ..feature import Feature


class Loadavg(Feature):
    NAME = "loadavg"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.avg = 0

    def on_step(self, step):
        if step != "RUN" or self.sim.t % self.params["period"] != 0:
            return
        states = (READY, RUNNING, BLOCKED) if self.params["blocked"] else (READY, RUNNING)
        n = sum(1 for p in self.sim.procs if p.state in states)
        k = self.params["k"]
        self.avg = (self.avg * (k - 1) + 100 * n) // k
        self.sim.emit("LOAD", n, self.avg)
