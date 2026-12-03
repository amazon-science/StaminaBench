"""Outsourcing: a job that moves to a station whose queue holds at least `limit` jobs makes the station outsource a
job, the arriving one or, by `pick` LEAST, the least urgent of the queue and the arriving one. The outsourced job
waits off-site for its ticks left plus `extra` ticks; its operation is then ended and it goes on with its route."""

from ..feature import Feature

MOVES = ("RELEASE", "MOVE")  # the queue entries of a job that moves to the station of an operation


class Outsourcing(Feature):
    NAME = "outsourcing"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {}  # job -> its OUTSOURCE events

    def hold_entry(self, job, station, how):
        queue = self.sim.queues[station]
        if how not in MOVES or len(queue) < self.params["limit"]:
            return False
        chosen = job if self.params["pick"] == "ARRIVING" else self.least_urgent(queue + [job])
        self.outsource(chosen, station)
        return chosen is job

    def least_urgent(self, jobs):
        """The least urgent of `jobs`, the last of them among equally urgent ones."""
        return min(reversed(jobs), key=self.sim.rank)

    def outsource(self, job, station):
        self.sim.emit("OUTSOURCE", job.name, station)
        self.count[job] = self.count.get(job, 0) + 1
        ticks = job.left + self.params["extra"]
        job.at = station  # it comes back at the station of the operation
        job.pc += 1  # the operation is behind it: when its wait ends it goes on with the step after it
        self.sim.wait_until(job, "OUTSOURCED", self.sim.t + ticks)

    def job_fields(self, job):
        return (self.count.get(job, 0),)
