"""Ovens: the step V waits for the oven, which bakes jobs in batches. The oven step at the end of the wakeups step
ends the batch whose time is up and starts a new one when enough jobs wait or the first of them has waited long
enough."""

from ..core_names import TERMINATED
from ..feature import Feature


class Ovens(Feature):
    NAME = "ovens"
    STEPS = ("V",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.queue = []  # (job, bake time, tick of its V step) of the jobs that wait for the oven, in queue order
        self.batch = []  # (job, tick at which its bake ends) of the jobs in the oven, in batch order
        self.until = None  # the tick at which the batch in the oven ends, or None when the oven is free
        self.batches = 0
        self.baked = 0  # jobs that the batches took

    def step(self, job, op, ticks):
        self.queue.append((job, ticks, self.sim.t))
        self.sim.wait(job, "OVEN")
        return True

    def on_step(self, step):
        if step != "WAKE":
            return
        t = self.sim.t
        if self.until is not None:
            for job, end in [entry for entry in self.batch if entry[1] == t]:
                if job.state in TERMINATED:  # an earlier wakeup of this step ended it
                    continue
                self.batch = [entry for entry in self.batch if entry[0] is not job]
                self.sim.wake(job)
            if self.until == t:
                self.sim.emit("OVEN_END", self.batches)
                self.until = None
                self.batch = []
        if self.until is None and self.queue and (len(self.queue) >= self.params["capacity"]
                                                  or t - self.queue[0][2] >= self.params["maxwait"]):
            self.start_batch(t)

    def start_batch(self, t):
        if self.params["fill"] == "FIFO":
            members = self.queue[:self.params["capacity"]]
        else:
            members = sorted(self.queue, key=lambda entry: -self.sim.rank(entry[0]))[:self.params["capacity"]]
        self.queue = [entry for entry in self.queue if entry not in members]
        longest = max(ticks for _, ticks, _ in members)
        self.until = t + longest
        self.batch = [(job, t + (longest if self.params["bake"] == "BATCH" else ticks)) for job, ticks, _ in members]
        self.batches += 1
        self.baked += len(members)
        self.sim.emit("OVEN_START", self.batches, len(members), longest)

    def on_terminate(self, job):
        self.queue = [entry for entry in self.queue if entry[0] is not job]
        self.batch = [entry for entry in self.batch if entry[0] is not job]

    def report(self):
        return [f"OVEN {self.batches} {self.baked} {len(self.queue)}"]
