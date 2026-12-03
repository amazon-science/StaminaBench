"""Cancelling: the command CANCEL, at once or, for a job on a machine, when it leaves the machine."""

from ..core_names import BUSY, CANCELLED, TERMINATED
from ..feature import Feature


class Cancel(Feature):
    NAME = "cancel"
    COMMANDS = ("CANCEL",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.pending = set()

    def command(self, name, fields):
        job = self.sim.by_name.get(fields["name"])
        if job is None or job.state in TERMINATED or job in self.pending:
            self.sim.emit("CANCEL_FAILED", fields["name"])
            return
        if job.state == BUSY and self.params["mode"] == "AFTER":
            self.pending.add(job)
            self.sim.emit("CANCEL_PENDING", job.name)
            return
        self.sim.terminate(job, CANCELLED)

    def on_leave_machine(self, job, machine, how):
        # how TERMINATE: another feature terminates the job, which is then cancelled only once, by that feature
        if job in self.pending and how != "TERMINATE" and job.state not in TERMINATED:
            self.sim.terminate(job, CANCELLED)

    def on_terminate(self, job):
        self.pending.discard(job)
