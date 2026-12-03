"""Cycle: the rule CYCLE, which serves the families of jobs (setups) in turn at each station. The last family of a
station is that of the job of its last START. By a parameter, the jobs of the family after the last family come first
(EACH) or those of the last family itself (EXHAUST), and then the other families cyclically; within a family, the jobs
come by the tie-break of the rules, by ticks left or by urgency."""

from ..feature import Feature

FAMILIES = 3


class Cycle(Feature):
    NAME = "cycle"
    RULES = ("CYCLE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.last = {}  # station -> the family of the job of the last START at the station

    def family(self, job):
        return self.sim.feature("setups").family_of(job)

    def on_start(self, job, machine):
        self.last[machine.station] = self.family(job)

    def first_family(self, station):
        last = self.last.get(station)
        if last is None:
            return 1
        return last if self.params["mode"] == "EXHAUST" else last % FAMILIES + 1

    def within(self, job):
        if self.params["within"] == "SPT":
            return job.left
        if self.params["within"] == "PRIORITY":
            return -self.sim.rank(job)
        return 0

    def order(self, queue, station):
        first = self.first_family(station)
        return self.sim.ranked(queue, lambda j: ((self.family(j) - first) % FAMILIES, self.within(j)))
