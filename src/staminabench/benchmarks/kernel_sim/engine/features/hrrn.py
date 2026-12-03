"""The policy HRRN, highest response ratio next: the ratio (w + s) / s of a ready process, with w its waiting time and
s the ticks left of its current C instruction, the highest first. It never preempts, and it has the core's time
slices or none."""

from fractions import Fraction

from ..feature import Feature


class Hrrn(Feature):
    NAME = "hrrn"
    POLICIES = ("HRRN",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.entered = {}  # proc -> the tick at which it last entered the ready queue

    def on_enter_ready(self, proc, how):
        self.entered[proc] = self.sim.t

    def waited(self, proc):
        if self.params["wait"] == "TOTAL":
            return proc.ready_time
        return self.sim.t - self.entered[proc]  # one tick per run step since it entered

    def ratio(self, proc):
        return Fraction(self.waited(proc) + proc.left, proc.left)

    def order(self, ready):
        return sorted(ready, key=lambda p: -self.ratio(p))  # stable: queue order among equal ratios

    def slice_of(self, proc):
        return self.sim.spec["slice"] if self.params["slices"] else None
