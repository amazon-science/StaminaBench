"""Srpt: the rule SRPT, shortest remaining processing time: SPT that preempts. When no queued job can start, the first
job in rule order preempts the job with the most ticks left on a machine of its station, the one on the last machine
among equals, when that job has at least `margin` more ticks left. By a parameter, the more urgent of two queued jobs
with equally many ticks left comes first."""

from ..feature import Feature
from .wspt import urgency


class Srpt(Feature):
    NAME = "srpt"
    RULES = ("SRPT",)

    def order(self, queue, station):
        return self.sim.ranked(queue, lambda j: (j.left, urgency(self.sim, j, self.params["ties"])))

    def victim(self, first, busy):
        most = max(busy, key=lambda j: (j.left, j.machine.index))
        return most if most.left - first.left >= self.params["margin"] else None
