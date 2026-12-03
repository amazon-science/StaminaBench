"""Tooling: three tools, one of each. The step T<k> says that the operation after it needs tool k. A job takes the tool
at its START and returns it when it leaves the machine; a returned tool may need cleaning ticks. A job whose tool is
not free cannot start, and the station skips it (SKIP) or, when it is the first job in rule order, starts no job of
its queue (BLOCK). It can preempt only the job that holds its tool, when the tool needs no cleaning."""

from ..feature import Feature

TOOLS = (1, 2, 3)


class Tooling(Feature):
    NAME = "tooling"
    STEPS = ("T",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.holder = {k: None for k in TOOLS}
        self.free_at = {k: 0 for k in TOOLS}  # first tick at which a returned tool is clean again
        self.uses = {k: 0 for k in TOOLS}
        self.held = {k: 0 for k in TOOLS}  # run steps during which a job held the tool

    def step(self, job, op, arg):
        return False

    def need(self, job):
        """The tool that the operation of `job` needs: the step right before that operation is T<k>. Else None."""
        if job.pc == 0:
            return None
        op, arg = job.route[job.pc - 1]
        return arg if op == "T" else None

    def blocked(self, job, machine):
        """Whether the tool of `job` keeps it from starting on `machine`. On a busy machine, which `job` would take by
        preemption, the job on it returns its tool first, and the tool is then free when it needs no cleaning."""
        k = self.need(job)
        if k is None:
            return False
        holder = self.holder[k]
        if holder is None:
            return self.free_at[k] > self.sim.t
        return holder is not machine.job or self.params["clean"] > 0

    def can_start(self, job, machine):
        if self.blocked(job, machine):
            return False
        if self.params["blocked"] == "SKIP" or machine.job is not None:
            return True
        first = self.sim.rule_order(job.station)[0]
        return first is job or not self.blocked(first, machine)

    def on_start(self, job, machine):
        k = self.need(job)
        if k is not None:
            self.holder[k] = job
            self.uses[k] += 1

    def on_leave_machine(self, job, machine, how):
        for k in TOOLS:
            if self.holder[k] is job:
                self.holder[k] = None
                self.free_at[k] = self.sim.t + self.params["clean"]

    def on_step(self, step):
        if step == "RUN":
            for k in TOOLS:
                if self.holder[k] is not None:
                    self.held[k] += 1

    def report(self):
        return [f"TOOL {k} {self.uses[k]} {self.held[k]}" for k in TOOLS]
