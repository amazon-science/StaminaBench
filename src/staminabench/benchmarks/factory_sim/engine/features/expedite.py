"""Expediting: the command EXPEDITE sets the priority of a job, and by a parameter moves a queued job to the head of
its queue."""

from ..core_names import QUEUED, TERMINATED
from ..feature import Feature


class Expedite(Feature):
    NAME = "expedite"
    COMMANDS = ("EXPEDITE",)

    def command(self, name, fields):
        job = self.sim.by_name.get(fields["name"])
        prio = int(fields["prio"])
        if (job is None or job.state in TERMINATED
                or (self.params["allow"] == "RAISE" and self.sim.rank_of(prio) <= self.sim.rank(job))):
            self.sim.emit("EXPEDITE_FAILED", fields["name"])
            return
        job.prio = prio
        self.sim.emit("EXPEDITED", job.name, prio)
        if job.state == QUEUED and self.params["head"]:
            queue = self.sim.queues[job.station]
            queue.remove(job)
            queue.insert(0, job)
