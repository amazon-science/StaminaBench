"""Work rules: the dispatching rules MWKR (most work remaining first) and LWKR (least work remaining first)."""

from ..core_names import STATION_LETTERS
from ..feature import Feature


def work_remaining(sim, job):
    """The ticks left of the operation of the queued `job` plus all the ticks of every later operation of its route:
    the operation steps after the step of its operation, each for the quantity of the job when lotsize is on."""
    lots = sim.feature("lotsize")
    later = [n for op, n in job.route[job.pc + 1:] if op in STATION_LETTERS]
    if lots is not None:
        later = [lots.operation_ticks(job, n) for n in later]
    return job.left + sum(later)


class Workrules(Feature):
    NAME = "workrules"
    RULES = ("MWKR", "LWKR")

    def order(self, queue, station):
        sign = -1 if self.sim.spec["rule"] == "MWKR" else 1
        return self.sim.ranked(queue, lambda j: sign * work_remaining(self.sim, j))
