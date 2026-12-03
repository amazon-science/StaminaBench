"""Histograms: report lines that count the passengers by their wait, ride and trip times, in four buckets."""

from ..core_names import DONE
from ..feature import Feature


class Histogram(Feature):
    NAME = "histogram"

    def counts(self, times):
        bounds = list(self.params["bounds"])
        if self.params["form"] == "CUMULATIVE":
            return [sum(x < b for x in times) for b in bounds] + [len(times)]
        lows = [0] + bounds
        highs = bounds + [None]
        return [sum(lo <= x and (hi is None or x < hi) for x in times) for lo, hi in zip(lows, highs)]

    def report(self):
        sim = self.sim
        counted = [p for p in sim.passengers if self.params["who"] == "ALL" or p.state == DONE]
        trips = [(sim.t if p.finish is None else p.finish) - p.created for p in counted]
        lines = []
        for label, times in (("WAITS", [p.wait for p in counted]), ("RIDES", [p.ride for p in counted]),
                             ("TRIPS", trips)):
            lines.append(" ".join(str(x) for x in [label] + self.counts(times)))
        return lines
