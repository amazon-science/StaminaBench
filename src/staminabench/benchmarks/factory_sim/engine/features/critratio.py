"""Critical ratio: the dispatching rule CR, smallest critical ratio first, where the critical ratio of a queued job
with a due date is (due date − tick) / work remaining, an exact fraction; jobs without a due date come last."""

from fractions import Fraction

from ..feature import Feature
from .slack import due_date
from .workrules import work_remaining


class Critratio(Feature):
    NAME = "critratio"
    RULES = ("CR",)

    def order(self, queue, station):
        def key(job):
            due = due_date(self.sim, job)
            if due is None:
                return (1, 0)
            return (0, Fraction(due - self.sim.t, work_remaining(self.sim, job)))
        return self.sim.ranked(queue, key)
