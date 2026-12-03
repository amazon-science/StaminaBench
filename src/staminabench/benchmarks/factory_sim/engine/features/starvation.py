"""Starvation: a queued job whose last QUEUE event is at least `limit` ticks old starves, and the starving jobs come
first in rule order, the one that entered its queue first leading (`order` LONGEST) or in their rule order (RULE)."""

from ..feature import Feature


class Starvation(Feature):
    NAME = "starvation"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.entered = {}  # job -> the tick of its last QUEUE event

    def on_queue(self, job, station, how):
        self.entered[job] = self.sim.t

    def reorder(self, jobs, station):
        starving = [j for j in jobs if self.sim.t - self.entered[j] >= self.params["limit"]]
        if self.params["order"] == "LONGEST":
            starving.sort(key=lambda j: self.entered[j])  # stable: equal stays keep their order
        return starving + [j for j in jobs if j not in starving]
