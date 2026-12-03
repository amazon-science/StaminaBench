"""Trace: the command TRACE traces a job until it terminates or, by `until` FINISH, until its next FINISH event. At
the end of every run step, every traced job that a machine processed (or, by `mode` HELD, that is on a machine)
writes an event with its ticks left. By `follow`, the children and the replacement of a traced job are traced from
their creation."""

from ..core_names import TERMINATED
from ..feature import Feature


class Trace(Feature):
    NAME = "trace"
    COMMANDS = ("TRACE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.traced = set()
        self.processed = set()  # the jobs processed in this run step

    def command(self, name, fields):
        job = self.sim.by_name.get(fields["name"])
        if job is None or job.state in TERMINATED or job in self.traced:
            self.sim.emit("TRACE_FAILED", fields["name"])
            return
        self.sim.emit("TRACED", job.name, job.state)
        self.traced.add(job)

    def on_create(self, job, parent):
        """A child of an S step or a replacement: `parent` is its job, which a replacement's has not left yet (replace
        comes before trace in the registry, so the replaced job is still traced in its clean-up)."""
        if self.params["follow"] and parent in self.traced:
            self.traced.add(job)

    def before_finish(self, job, machine):
        if self.params["until"] == "FINISH":
            self.traced.discard(job)
        return False

    def ran(self, job, machine):
        self.processed.add(job)

    def on_step(self, step):
        if step != "RUN":
            return
        for machine in self.sim.machines:
            job = machine.job
            if job in self.traced and (job in self.processed or self.params["mode"] == "HELD"):
                self.sim.emit("TRACE", job.name, machine.name, job.left)
        self.processed.clear()

    def on_terminate(self, job):
        self.traced.discard(job)
