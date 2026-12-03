"""Replacement: a job that terminates SCRAPPED or CANCELLED, whatever the cause, is replaced in its clean-up by a new
job `<job>r` with the same priority and its whole route or the rest of it. A replacement is not replaced again."""

from ..core_names import CANCELLED, SCRAPPED
from ..feature import Feature
from .reroute import next_operation


class Replace(Feature):
    NAME = "replace"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.routes = {}  # job -> the route with which it was created
        self.replacements = set()
        self.fresh = set()  # replacements that have not entered a queue yet (queue HEAD)

    def on_create(self, job, parent):
        self.routes[job] = list(job.route)

    def on_terminate(self, job):
        self.fresh.discard(job)
        if job.state not in (SCRAPPED, CANCELLED) or job in self.replacements:
            return
        if self.params["route"] == "WHOLE":
            route = self.routes[job]
        else:
            start = next_operation(job)
            if start is None:  # no operation is left in its route
                return
            route = job.route[start:]
        new = self.sim.create(job.name + "r", job.prio, list(route))
        self.replacements.add(new)
        for f in self.sim.features:
            f.on_create(new, job)
        self.sim.emit("REPLACE", job.name, new.name)
        if self.params["queue"] == "HEAD":
            self.fresh.add(new)
        self.sim.admit(new)

    def queue_head(self, job, station, how):
        return job in self.fresh

    def on_queue(self, job, station, how):
        self.fresh.discard(job)
