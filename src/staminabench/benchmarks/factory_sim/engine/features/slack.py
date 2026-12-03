"""Slack: the dispatching rule SLACK, least slack first, where the slack of a queued job with a due date is its due
date minus the tick minus its work remaining; jobs without a due date come last."""

from ..feature import Feature
from .workrules import work_remaining


def due_date(sim, job):
    """The due date of `job` (see duedates), or None."""
    return sim.feature("duedates").due_of(job)


class Slack(Feature):
    NAME = "slack"
    RULES = ("SLACK",)

    def order(self, queue, station):
        def key(job):
            due = due_date(self.sim, job)
            if due is None:
                return (1, 0)
            return (0, due - self.sim.t - work_remaining(self.sim, job))
        return self.sim.ranked(queue, key)
