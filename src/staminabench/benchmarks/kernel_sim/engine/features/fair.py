"""The policy FAIR: a virtual runtime that grows by a weight per tick run, the least virtual runtime first, and
preemption with a granularity."""

from ..feature import Feature
from .slices import band


class Fair(Feature):
    NAME = "fair"
    POLICIES = ("FAIR",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.vr = {}  # proc -> virtual runtime, from its first entry into the ready queue

    def least(self, proc):
        """The least virtual runtime of the processes other than `proc` in the ready queue or on a CPU, or None."""
        others = [p for p in self.sim.ready if p is not proc] + [p for p in self.sim.running if p is not None]
        return min((self.vr[p] for p in others), default=None)

    def on_enter_ready(self, proc, how):
        if proc not in self.vr:
            least = self.least(proc)
            self.vr[proc] = 0 if least is None else least

    def on_wake(self, proc):
        least = self.least(proc)
        if self.params["wake"] == "CATCH_UP" and least is not None:
            self.vr[proc] = max(self.vr[proc], least)

    def ran(self, proc, cpu):
        self.vr[proc] += self.params["weights"][band(self.sim, proc)]

    def order(self, ready):
        return sorted(ready, key=lambda p: self.vr[p])  # stable: queue order among ties

    def slice_of(self, proc):
        return None

    def victim(self, first, running):
        worst = max(running, key=lambda p: (self.vr[p], p.cpu))
        return worst if self.vr[worst] - self.vr[first] >= self.params["gran"] else None
