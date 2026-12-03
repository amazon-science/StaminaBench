"""Operators: a pool of operators shared by all stations. A job starts only when an operator is free; it takes one at
its START (the lowest-numbered free one, or the one free the longest), which stays with it for its first `load`
processed run steps (LOAD) or its whole operation (WHOLE), and is free again at once when the job leaves the machine
before that. When no operator is free, a job can preempt only a job that has an operator."""

from ..feature import Feature


class Operators(Feature):
    NAME = "operators"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.numbers = range(1, params["count"] + 1)
        self.job_of = {k: None for k in self.numbers}  # operator -> the job it is with
        self.operator = {}  # job -> its operator
        self.processed = {}  # job -> run steps in which it was processed with its operator
        self.free_since = {k: 0 for k in self.numbers}
        self.starts = {k: 0 for k in self.numbers}
        self.ticks = {k: 0 for k in self.numbers}  # run steps during which it was with a job

    def free(self):
        return [k for k in self.numbers if self.job_of[k] is None]

    def can_start(self, job, machine):
        """On a busy machine, which `job` would take by preemption, the job on it frees its operator first."""
        return bool(self.free()) or machine.job in self.operator

    def on_start(self, job, machine):
        free = self.free()
        k = min(free, key=lambda n: self.free_since[n]) if self.params["pick"] == "IDLE" else free[0]
        self.job_of[k] = job
        self.operator[job] = k
        self.processed[job] = 0
        self.starts[k] += 1

    def release(self, job):
        k = self.operator.pop(job)
        self.job_of[k] = None
        self.free_since[k] = self.sim.t

    def on_leave_machine(self, job, machine, how):
        if job in self.operator:
            self.release(job)

    def ran(self, job, machine):
        if job in self.operator:
            self.processed[job] += 1

    def on_step(self, step):
        if step != "RUN":
            return
        for k in self.numbers:
            job = self.job_of[k]
            if job is None:
                continue
            self.ticks[k] += 1
            if self.params["mode"] == "LOAD" and self.processed[job] >= self.params["load"]:
                self.release(job)

    def report(self):
        return [f"OPERATOR {k} {self.starts[k]} {self.ticks[k]}" for k in self.numbers]
