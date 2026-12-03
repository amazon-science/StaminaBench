"""The policies SJF and SRTF: the ready processes with the fewest ticks left of their current C instruction first,
without time slices. SRTF preempts the running process with the most ticks left when the first ready process has
enough fewer."""

from ..feature import Feature


class Sjf(Feature):
    NAME = "sjf"
    POLICIES = ("SJF", "SRTF")

    def order(self, ready):
        if self.params["ties"] == "URGENCY":
            return sorted(ready, key=lambda p: (p.left, -self.sim.rank(p)))  # stable: queue order among ties
        return sorted(ready, key=lambda p: p.left)

    def slice_of(self, proc):
        return None

    def victim(self, first, running):
        if self.sim.spec["policy"] != "SRTF":
            return None
        worst = max(running, key=lambda p: (p.left, p.cpu))
        return worst if worst.left - first.left >= self.params["margin"] else None
