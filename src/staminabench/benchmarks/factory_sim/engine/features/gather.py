"""Gather points: the step G waits until a group of jobs of the size of the point waits there, and then the group goes
on together. Groups that can no longer fill are disbanded once every job that has not terminated waits at a gather
point and no command is left."""

from ..core_names import SCRAPPED, TERMINATED
from ..feature import Feature

POINTS = (1, 2)


class Gather(Feature):
    NAME = "gather"
    STEPS = ("G",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.waiting = {g: [] for g in POINTS}  # in the order of arrival
        self.groups = {g: 0 for g in POINTS}

    def ordered(self, jobs):
        """The jobs of a group in the order in which they go on."""
        if self.params["order"] == "ARRIVAL":
            return list(jobs)
        return sorted(jobs, key=lambda j: -self.sim.rank(j))

    def step(self, job, op, g):
        if len(self.waiting[g]) + 1 < self.params["sizes"][g - 1]:
            self.waiting[g].append(job)
            self.sim.wait(job, "GATHER")
            return True
        self.sim.emit("GATHERED", job.name, g)
        self.groups[g] += 1
        group = self.ordered(self.waiting[g] + [job])
        self.waiting[g] = []
        for member in group:
            if member.state in TERMINATED:
                continue
            if member is job:
                self.sim.proceed(job)
            else:
                self.sim.wake(member)
        return True

    def on_step(self, step):
        """After the completion step: disband the groups when no group can fill any more."""
        if step != "COMPLETION" or self.sim.next_command < len(self.sim.commands):
            return
        waiters = sum(len(self.waiting[g]) for g in POINTS)
        if waiters == 0 or waiters != len(self.sim.live()):
            return
        for g in POINTS:
            if not self.waiting[g]:
                continue
            self.sim.emit("DISBANDED", g)
            group = self.ordered(self.waiting[g])
            self.waiting[g] = []
            for member in group:
                if member.state in TERMINATED:
                    continue
                if self.params["leftover"] == "GO":
                    self.sim.wake(member)
                else:
                    self.sim.terminate(member, SCRAPPED)

    def on_terminate(self, job):
        for waiting in self.waiting.values():
            if job in waiting:
                waiting.remove(job)

    def report(self):
        return [f"GATHER {g} {len(self.waiting[g])} {self.groups[g]}" for g in POINTS]
