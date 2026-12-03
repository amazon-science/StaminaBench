"""Gridlock: right before the dispatch step, after the blocked jobs were unblocked, a set of stations whose machines are
all held by blocked jobs that wait for room at stations of the set, none of which has room, is a gridlock. One of
those blocked jobs is scrapped, the one created last or the least urgent one, until no gridlock is left."""

from ..core_names import SCRAPPED
from ..feature import Feature


class Gridlock(Feature):
    NAME = "gridlock"

    def gridlocked(self):
        """The blocked jobs that hold the machines of the stations in gridlock."""
        buffers = self.sim.feature("buffers")
        machines = {s: self.sim.station_machines(s) for s in self.sim.stations}
        stations = [s for s in self.sim.stations if all(m in buffers.held for m in machines[s])]
        removed = True
        while removed:
            removed = False
            for s in list(stations):
                targets = [buffers.held[m].operation()[0] for m in machines[s]]
                if any(t not in stations or buffers.has_room(t) for t in targets):
                    stations.remove(s)
                    removed = True
        return [buffers.held[m] for s in stations for m in machines[s]]

    def victim(self, jobs):
        if self.params["victim"] == "NEWEST":
            return max(jobs, key=lambda j: j.order)
        return min(jobs, key=lambda j: (self.sim.rank(j), -j.order))

    def on_step(self, step):
        if step != "PRE_DISPATCH":
            return
        while True:
            jobs = self.gridlocked()
            if not jobs:
                return
            job = self.victim(jobs)
            self.sim.emit("GRIDLOCK", job.name)
            self.sim.terminate(job, SCRAPPED)
