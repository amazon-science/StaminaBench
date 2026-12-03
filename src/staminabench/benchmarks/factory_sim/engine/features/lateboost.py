"""Late boost: a job with due date d is late from the start of tick d + 1 (event LATE, for the jobs that exist then),
and its effective priority is raised by `levels` levels (mode FLAT) or by one level per tick since d, by at most
`levels` (GROW)."""

from ..core_names import TERMINATED
from ..feature import Feature


class Lateboost(Feature):
    NAME = "lateboost"

    def priority(self, job, value):
        due = self.sim.feature("duedates").due_of(job)
        if due is None or self.sim.t <= due:
            return value
        levels = self.params["levels"]
        return self.sim.raised(value, levels if self.params["mode"] == "FLAT" else min(levels, self.sim.t - due))

    def on_step(self, step):
        if step != "START":
            return
        duedates = self.sim.feature("duedates")
        for job in self.sim.jobs:  # creation order
            if job.state not in TERMINATED and duedates.due_of(job) == self.sim.t - 1:
                self.sim.emit("LATE", job.name)
