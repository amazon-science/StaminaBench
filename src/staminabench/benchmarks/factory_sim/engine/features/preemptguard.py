"""Preemption guard: the run count of a job on a machine is the number of run steps since its START in which it was
processed. With `mode` LONG, a job whose run count is at least `guard` cannot be preempted; with SHORT, a job whose
run count is below `guard` cannot."""

from ..feature import Feature


class Preemptguard(Feature):
    NAME = "preemptguard"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {}  # job on a machine -> its run count

    def on_start(self, job, machine):
        self.count[job] = 0

    def ran(self, job, machine):
        self.count[job] += 1

    def may_preempt(self, first, victim):
        if self.params["mode"] == "LONG":
            return self.count[victim] < self.params["guard"]
        return self.count[victim] >= self.params["guard"]
