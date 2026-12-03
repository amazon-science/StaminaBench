"""Maximum flow time: a job expires `limit` ticks after its creation, at the start of the tick or right after the
completion step (parameter `point`), and is cancelled at once or, for a job on a machine by a parameter, when it
leaves the machine."""

from ..core_names import BUSY, CANCELLED, TERMINATED
from ..feature import Feature


class Maxflow(Feature):
    NAME = "maxflow"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.expired = set()  # jobs on a machine that expired and are cancelled when they leave it (mode AFTER)

    def on_step(self, step):
        if step != self.params["point"]:
            return
        due = [j for j in self.sim.jobs if j.created + self.params["limit"] == self.sim.t]
        for job in due:  # creation order
            if job.state in TERMINATED:  # also one that the clean-up of an earlier expiry ended
                continue
            self.sim.emit("EXPIRED", job.name)
            if job.state == BUSY and self.params["mode"] == "AFTER":
                self.expired.add(job)
            else:
                self.sim.terminate(job, CANCELLED)

    def on_leave_machine(self, job, machine, how):
        # how TERMINATE: another feature terminates the job, which is then cancelled only once, by that feature
        if job in self.expired and how != "TERMINATE" and job.state not in TERMINATED:
            self.sim.terminate(job, CANCELLED)

    def on_terminate(self, job):
        self.expired.discard(job)
