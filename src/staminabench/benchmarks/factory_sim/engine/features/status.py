"""Status: the command STATUS writes the state of a job with its fields, when it takes effect or at the end of the
run step of its tick."""

from ..core_names import BUSY, QUEUED, TERMINATED, WAITING
from ..feature import Feature
from .buffers import BLOCKED


class Status(Feature):
    NAME = "status"
    COMMANDS = ("STATUS",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.pending = []  # names of the STATUS commands of this tick whose lines come at the end of the run step

    def command(self, name, fields):
        if self.params["when"] == "NOW":
            self.write(fields["name"])
        else:
            self.pending.append(fields["name"])

    def on_step(self, step):
        if step == "RUN":
            for name in self.pending:
                self.write(name)
            self.pending = []

    def write(self, name):
        job = self.sim.by_name.get(name)
        if job is None:
            self.sim.emit("STATUS_FAILED", name)
            return
        assert job.state is not None, f"{job.name} has no state"
        place, left = self.place(job)
        prio = "-" if job.state in TERMINATED else self.sim.effective(job)
        self.sim.emit("STATUS", job.name, job.state, place, left, prio, job.work, job.queue_time)

    def place(self, job):
        """The place and the ticks left fields of `job`."""
        if job.state == QUEUED:
            return job.station, job.left
        if job.state == BUSY:
            return job.machine.name, job.left
        if job.state == WAITING:
            return self.last_wait(job), "-"
        if job.state == BLOCKED:
            buffers = self.sim.feature("buffers")
            return next(s for s, jobs in buffers.blocked.items() if job in jobs), "-"
        return "-", "-"

    def last_wait(self, job):
        """The reason of the last WAIT event of `job`."""
        for line in reversed(self.sim.events):
            parts = line.split()
            if parts[1] == "WAIT" and parts[2] == job.name:
                return parts[3]
        raise AssertionError(f"{job.name} waits without a WAIT event")
