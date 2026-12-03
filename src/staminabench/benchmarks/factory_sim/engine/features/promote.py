"""Promotion: the step P<k> sets the priority of the job to k for the rest of its route, or promotes it (its
effective priority) until it ends or starts the operation after the step."""

from ..feature import Feature


class Promote(Feature):
    NAME = "promote"
    STEPS = ("P",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.promoted = {}  # job -> the k of the P step that promotes it (scopes END and START)

    def given(self, k, value):
        """The priority that a P step with priority k gives to a job of priority `value`."""
        return k if self.params["mode"] == "SET" else self.sim.more_urgent(k, value)

    def step(self, job, op, arg):
        self.sim.emit("PROMOTED", job.name, arg)
        if self.params["scope"] == "ROUTE":
            job.prio = self.given(arg, job.prio)
        else:
            self.promoted[job] = arg
        return False

    def priority(self, job, value):
        if job not in self.promoted:
            return value
        return self.given(self.promoted[job], value)

    def on_start(self, job, machine):
        if self.params["scope"] == "START":
            self.promoted.pop(job, None)

    def on_leave_machine(self, job, machine, how):
        if self.params["scope"] == "END" and how == "FINISH":
            self.promoted.pop(job, None)

    def on_terminate(self, job):
        self.promoted.pop(job, None)
