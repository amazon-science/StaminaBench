"""Service level: the deadline of a job with a due date d is d + `grace`. At the end of the run step of the tick of
its deadline, after every other event of the step, a job that has not terminated writes BREACH. The report line
`SLA <met> <missed> <open> <worst>` counts the jobs with a due date: DONE by the deadline, DONE later (and, by
`others` MISSED, those that terminated in another state), the others; worst is the largest finish tick minus due date
of the DONE ones, or `-`."""

from ..core_names import DONE, TERMINATED
from ..feature import Feature


class Sla(Feature):
    NAME = "sla"

    def due(self, job):
        return self.sim.feature("duedates").due_of(job)

    def on_step(self, step):
        if step != "RUN":
            return
        for job in self.sim.jobs:  # creation order
            due = self.due(job)
            if due is not None and due + self.params["grace"] == self.sim.t and job.state not in TERMINATED:
                self.sim.emit("BREACH", job.name)

    def report(self):
        met = missed = still = 0
        worst = None
        for job in self.sim.jobs:
            due = self.due(job)
            if due is None:
                continue
            if job.state == DONE:
                late = job.finish - due
                worst = late if worst is None else max(worst, late)
                if late <= self.params["grace"]:
                    met += 1
                else:
                    missed += 1
            elif job.state in TERMINATED and self.params["others"] == "MISSED":
                missed += 1
            else:
                still += 1
        return [f"SLA {met} {missed} {still} {'-' if worst is None else worst}"]
