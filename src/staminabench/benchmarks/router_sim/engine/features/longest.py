"""Longest queue: the scheduling policy HEAVIEST. A port serves first the priority whose packets that it may send have
the largest load, the sum of their sizes (BYTES) or their number (PACKETS); of equal loads the higher priority (HIGH)
or the lower one (LOW) comes first. The packets of one priority are considered in queue order."""

from ..feature import Feature


class Longest(Feature):
    NAME = "longest"
    POLICIES = ("HEAVIEST",)

    def load(self, packets, prio):
        mine = [p for p in packets if p.prio == prio]
        return len(mine) if self.params["count"] == "PACKETS" else sum(p.size for p in mine)

    def rank(self, packets, port):
        tie = 1 if self.params["tie"] == "HIGH" else -1
        order = sorted((1, 2, 3), key=lambda k: (-self.load(packets, k), tie * k))
        return sorted(packets, key=lambda p: (order.index(p.prio), p.seq))
