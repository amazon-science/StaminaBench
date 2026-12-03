"""Lookahead: a queued job is clear when the queue of the station of its next operation holds fewer than `limit`
other jobs; a job without a next operation is clear when `final` is on. The clear jobs come first in rule order."""

from ..core_names import STATION_LETTERS
from ..feature import Feature


class Lookahead(Feature):
    NAME = "lookahead"

    def clear(self, job):
        station = next((op for op, _ in job.route[job.pc + 1:] if op in STATION_LETTERS), None)
        if station is None:
            return self.params["final"]
        return sum(1 for j in self.sim.queues[station] if j is not job) < self.params["limit"]

    def reorder(self, jobs, station):
        clear = [j for j in jobs if self.clear(j)]
        return clear + [j for j in jobs if j not in clear]
