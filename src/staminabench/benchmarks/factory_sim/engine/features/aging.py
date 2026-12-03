"""Aging: in every run step, a job in a queue (ages QUEUED), or also a waiting one (WAITING), ages by 1, and its age
raises its effective priority by one level per `period` ticks of age, by at most `cap` levels. The age goes back to 0
whenever the job leaves a machine (reset MACHINE), so that a job keeps the age it had in the queue while it is on a
machine and is not preempted back at once by the job it preempted; or it never does (NEVER)."""

from ..core_names import QUEUED, WAITING
from ..feature import Feature


class Aging(Feature):
    NAME = "aging"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.age = {}  # job -> age
        self.states = (QUEUED,) if params["ages"] == "QUEUED" else (QUEUED, WAITING)

    def priority(self, job, value):
        return self.sim.raised(value, min(self.params["cap"], self.age.get(job, 0) // self.params["period"]))

    def on_leave_machine(self, job, machine, how):
        if self.params["reset"] == "MACHINE":
            self.age[job] = 0

    def on_step(self, step):
        if step != "RUN":
            return
        for job in self.sim.jobs:
            if job.state in self.states:
                self.age[job] = self.age.get(job, 0) + 1
