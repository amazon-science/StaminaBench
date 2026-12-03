"""Aging: a process ages by 1 per tick that it waits in the ready queue, and its age, which goes back to 0 when it
leaves its CPU, raises its effective priority. A running process keeps its age, so that a process that aged enough
to preempt another one is not preempted back at once."""

from ..feature import Feature


class Aging(Feature):
    NAME = "aging"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.age = {}  # proc -> age

    def priority(self, proc, value):
        levels = min(self.params["cap"], self.age.get(proc, 0) // self.params["period"])
        return self.sim.raised(value, levels)

    def on_leave_cpu(self, proc, how):
        self.age[proc] = 0

    def on_step(self, step):
        if step == "RUN":
            for proc in self.sim.ready:
                self.age[proc] = self.age.get(proc, 0) + 1
