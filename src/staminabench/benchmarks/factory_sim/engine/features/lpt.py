"""Lpt: the rule LPT, longest processing time: the most ticks left first. By a parameter, the more urgent of two jobs
with equally many ticks left comes first."""

from ..feature import Feature
from .wspt import urgency


class Lpt(Feature):
    NAME = "lpt"
    RULES = ("LPT",)

    def order(self, queue, station):
        return self.sim.ranked(queue, lambda j: (-j.left, urgency(self.sim, j, self.params["ties"])))
