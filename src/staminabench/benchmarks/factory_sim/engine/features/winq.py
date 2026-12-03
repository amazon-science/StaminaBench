"""Next queue: the rules WINQ (least work in next queue first) and NINQ (fewest jobs in next queue first). The next
queue of a queued job is made of the jobs in the queue of the station of its next operation, without the job itself,
and, with `count` STATION, the jobs on the machines of that station. A job without a next operation has an empty next
queue."""

from ..core_names import STATION_LETTERS
from ..feature import Feature


class Winq(Feature):
    NAME = "winq"
    RULES = ("WINQ", "NINQ")

    def next_queue(self, job):
        """The jobs of the next queue of the queued `job`."""
        station = next((op for op, _ in job.route[job.pc + 1:] if op in STATION_LETTERS), None)
        if station is None:
            return []
        jobs = [j for j in self.sim.queues[station] if j is not job]
        if self.params["count"] == "STATION":
            jobs += [m.job for m in self.sim.station_machines(station) if m.job is not None]
        return jobs

    def load(self, job):
        jobs = self.next_queue(job)
        if self.sim.spec["rule"] == "NINQ":
            return len(jobs)
        return sum(j.left for j in jobs)

    def order(self, queue, station):
        return self.sim.ranked(queue, self.load)
