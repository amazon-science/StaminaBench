"""Histogram: a report line per station that counts the run steps by the length of the station's queue in them, or
by its load (its queue and the jobs on its machines)."""

from ..feature import Feature


class Histogram(Feature):
    NAME = "histogram"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.counts = {s: {} for s in sim.stations}  # station -> length -> run steps with that length

    def length(self, station):
        n = len(self.sim.queues[station])
        if self.params["count"] == "LOAD":
            n += sum(1 for m in self.sim.station_machines(station) if m.job is not None)
        return n

    def on_step(self, step):
        if step != "RUN":
            return
        for station in self.sim.stations:
            n = self.length(station)
            self.counts[station][n] = self.counts[station].get(n, 0) + 1

    def report(self):
        lines = []
        for station in self.sim.stations:
            counts = self.counts[station]
            if self.params["form"] == "FULL":
                items = [str(counts.get(k, 0)) for k in range(max(counts, default=-1) + 1)]
            else:
                items = [f"{k}:{counts[k]}" for k in sorted(counts)]
            lines.append(" ".join(["HISTOGRAM", station] + items))
        return lines
