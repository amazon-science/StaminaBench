"""Recall: the command RECALL takes the job off a machine and puts it back in the queue of its station."""

from ..core_names import TERMINATED
from ..feature import Feature


class Recall(Feature):
    NAME = "recall"
    COMMANDS = ("RECALL",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.recalled = {}  # machine -> the tick of its latest recall

    def command(self, name, fields):
        machine = self.sim.machine_by_name.get(fields["machine"])
        if machine is None or machine.job is None:
            self.sim.emit("RECALL_FAILED", fields["machine"])
            return
        job = machine.job
        self.sim.emit("RECALLED", job.name, machine.name)
        self.recalled[machine] = self.sim.t
        self.sim.leave_machine(job, "RECALL")
        if job.state in TERMINATED:
            return
        if not self.sim.spec["resume"]:
            job.left = self.sim.operation_ticks(job)
        self.sim.enter_queue(job, machine.station, "RECALL", head=self.params["to"] == "HEAD")

    def machine_usable(self, machine):
        return not (self.params["rest"] and self.recalled.get(machine) == self.sim.t)
