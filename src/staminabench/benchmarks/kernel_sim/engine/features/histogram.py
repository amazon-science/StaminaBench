"""Event histogram: report lines that count the event lines by key (the event name, or BLOCK with its reason)."""

from ..feature import Feature


class Histogram(Feature):
    NAME = "histogram"

    def key(self, line):
        _, name, *fields = line.split()
        if name == "BLOCK" and self.params["blocks"] == "REASON":
            return f"BLOCK:{fields[1]}"
        return name

    def report(self):
        counts = {}  # key -> count, in the order in which the keys first appeared
        for line in self.sim.events:
            key = self.key(line)
            counts[key] = counts.get(key, 0) + 1
        keys = list(counts)
        if self.params["order"] == "NAME":
            keys = sorted(keys)
        elif self.params["order"] == "COUNT":
            keys = sorted(sorted(keys), key=lambda k: -counts[k])
        return [f"HIST {k} {counts[k]}" for k in keys]
