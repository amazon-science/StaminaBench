"""Inspection: the step Q. Every k-th inspection of the factory, or of a station, fails; a job that fails goes back to
the operation before Q, and a job that fails more than r times is scrapped."""

from ..core_names import SCRAPPED, STATION_LETTERS
from ..feature import Feature


class Inspection(Feature):
    NAME = "inspection"
    STEPS = ("Q",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.counts = {}  # FACTORY or a station -> inspections so far
        self.fails = {}  # job -> its FAIL events
        self.rework = set()  # jobs that failed and have not entered a queue since (rework HEAD)

    def step(self, job, op, arg):
        before = job.pc - 2  # the Q step is at job.pc - 1, and the operation right before it at job.pc - 2
        station = job.route[before][0]
        assert station in STATION_LETTERS, f"{job.name}: the step before Q is not an operation"
        counter = station if self.params["counter"] == "STATION" else "FACTORY"
        self.counts[counter] = self.counts.get(counter, 0) + 1
        if self.counts[counter] % self.params["every"]:
            self.sim.emit("PASS", job.name)
            return False
        self.sim.emit("FAIL", job.name)
        self.fails[job] = self.fails.get(job, 0) + 1
        if self.fails[job] > self.params["retries"]:
            self.sim.terminate(job, SCRAPPED)
            return True
        job.pc = before  # the route goes on with that operation: the job moves to its station again
        if self.params["rework"] == "HEAD":
            self.rework.add(job)
        return False

    def queue_head(self, job, station, how):
        return job in self.rework

    def on_queue(self, job, station, how):
        self.rework.discard(job)

    def on_terminate(self, job):
        self.rework.discard(job)

    def job_fields(self, job):
        return (self.fails.get(job, 0),)
