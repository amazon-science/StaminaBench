"""Kanban: a job can start its operation only when the station of its next operation can take it: one of its
machines holds no job, or fewer than `cards` jobs are in its queue, or, by a parameter, in its queue and on its
machines together. A job without a next operation can always start."""

from ..core_names import STATION_LETTERS
from ..feature import Feature


class Kanban(Feature):
    NAME = "kanban"

    def next_station(self, job):
        """The station of the first operation after the operation of `job` in its route, or None."""
        return next((op for op, _ in job.route[job.pc + 1:] if op in STATION_LETTERS), None)

    def can_start(self, job, machine):
        station = self.next_station(job)
        if station is None:
            return True
        machines = self.sim.station_machines(station)
        if any(m.job is None for m in machines):
            return True
        count = sum(1 for j in self.sim.queues[station] if j is not job)
        if self.params["count"] == "ALL":
            count += len(machines)  # every machine of the station holds a job
        return count < self.params["cards"]
