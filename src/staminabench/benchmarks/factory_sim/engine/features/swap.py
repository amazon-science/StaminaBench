"""Swap: the command SWAP makes two jobs in the queue of one station trade places in queue order, and, with `prio`,
also their priorities. A JOB field counts the SWAPPED events of each job."""

from ..core_names import QUEUED
from ..feature import Feature


class Swap(Feature):
    NAME = "swap"
    COMMANDS = ("SWAP",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.swaps = {}  # job -> the SWAPPED events that name it

    def command(self, name, fields):
        a, b = self.sim.by_name.get(fields["a"]), self.sim.by_name.get(fields["b"])
        if (a is None or b is None or a is b or a.state != QUEUED or b.state != QUEUED
                or a.station != b.station):
            self.sim.emit("SWAP_FAILED", fields["a"], fields["b"])
            return
        queue = self.sim.queues[a.station]
        i, k = queue.index(a), queue.index(b)
        queue[i], queue[k] = b, a
        if self.params["prio"]:
            a.prio, b.prio = b.prio, a.prio
        self.sim.emit("SWAPPED", a.name, b.name)
        for job in (a, b):
            self.swaps[job] = self.swaps.get(job, 0) + 1

    def job_fields(self, job):
        return (self.swaps.get(job, 0),)
