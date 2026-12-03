"""Costs: in every run step, a job that a machine charges (that processes it, or by `charge` HELD that it is on)
pays the rate of the machine's number; otherwise a job in a queue, or by `scope` ALL any job that has not terminated,
pays the waiting cost. A JOB field with the cost of each job and a total line."""

from ..core_names import QUEUED
from ..feature import Feature


class Costs(Feature):
    NAME = "costs"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.processed = set()  # the jobs processed in this run step
        self.machine_cost = {}  # job -> its machine cost
        self.waiting_cost = {}  # job -> its waiting cost

    def ran(self, job, machine):
        self.processed.add(job)

    def charged(self, job):
        return job.machine is not None and (job in self.processed or self.params["charge"] == "HELD")

    def on_step(self, step):
        if step != "RUN":
            return
        for job in self.sim.live():
            if self.charged(job):
                rate = self.params["rates"][job.machine.number - 1]
                self.machine_cost[job] = self.machine_cost.get(job, 0) + rate
            elif self.params["scope"] == "ALL" or job.state == QUEUED:
                self.waiting_cost[job] = self.waiting_cost.get(job, 0) + self.params["wait"]
        self.processed.clear()

    def job_fields(self, job):
        return (self.machine_cost.get(job, 0) + self.waiting_cost.get(job, 0),)

    def report(self):
        machine, waiting = sum(self.machine_cost.values()), sum(self.waiting_cost.values())
        return [f"COSTS {machine + waiting} {machine} {waiting}"]
