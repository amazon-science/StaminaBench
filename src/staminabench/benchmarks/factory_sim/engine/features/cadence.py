"""Cadence: a job that a RELEASE command creates at a tick that is not a multiple of the period is deferred in the
release queue, and the deferred jobs go on together at the next multiple, at the start of the tick or after the
commands."""

from ..feature import Feature

DEFERRED = "DEFERRED"


class Cadence(Feature):
    NAME = "cadence"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.released = set()  # the jobs that RELEASE commands created
        self.queue = []  # the release queue: the jobs in the state DEFERRED, in the order in which they entered it

    def on_release(self, job, fields):
        self.released.add(job)

    def hold_arrival(self, job):
        period = self.params["period"]
        if job not in self.released or self.sim.t % period == 0:
            return False
        self.sim.emit("DEFER", job.name, -(-self.sim.t // period) * period)
        job.state = DEFERRED
        self.queue.append(job)
        return True

    def next_job(self):
        if self.params["pick"] == "FIFO":
            return self.queue[0]
        return sorted(self.queue, key=lambda j: -self.sim.rank(j))[0]  # stable: queue order among ties

    def on_step(self, step):
        if step != self.params["point"] or self.sim.t % self.params["period"]:
            return
        while self.queue:
            job = self.next_job()
            self.queue.remove(job)
            self.sim.emit("LAUNCH", job.name)
            self.sim.admit(job, after=self)

    def on_terminate(self, job):
        if job in self.queue:
            self.queue.remove(job)
