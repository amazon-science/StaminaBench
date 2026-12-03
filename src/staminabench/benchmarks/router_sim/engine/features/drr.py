"""Deficit round robin: the scheduling policy DRR. Every port has a current priority and a deficit per priority. When
the port looks for a packet, the next priority that has packets becomes current and gains its quantum until the first
packet of the current priority fits its deficit; sending a packet takes its size from the deficit. By a parameter, a
priority whose last packet leaves the queue gets a deficit of 0 (ZERO) or keeps it (KEEP). The state changes only
under DRR."""

from ..core_names import QUEUED
from ..feature import Feature
from .roundrobin import turn_order


class Drr(Feature):
    NAME = "drr"
    POLICIES = ("DRR",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.current = {port: 3 for port in sim.ports}
        self.deficit = {port: {1: 0, 2: 0, 3: 0} for port in sim.ports}

    def quantum(self, prio):
        if self.params["weights"] == "SCALED":
            return self.params["quantum"] * (4 - prio)
        return self.params["quantum"]

    def rank(self, packets, port):
        """The selection changes the state of the port, but a second call with the same packets changes nothing: the
        first packet of the current priority then fits its deficit."""
        first = {}
        for p in sorted(packets, key=lambda p: p.seq):
            first.setdefault(p.prio, p)
        if first:
            prio, deficit = self.current[port], self.deficit[port]
            while prio not in first or first[prio].size > deficit[prio]:
                prio = next(k for k in turn_order(prio % 3 + 1) if k in first)
                deficit[prio] += self.quantum(prio)
            self.current[port] = prio
        order = turn_order(self.current[port])
        return sorted(packets, key=lambda p: (order.index(p.prio), p.seq))

    def emptied(self, port, prio):
        if self.params["empty"] == "ZERO" and all(p.prio != prio for p in port.queue):
            self.deficit[port][prio] = 0

    def on_send(self, port, packet):
        if self.sim.policy is self:
            self.deficit[port][packet.prio] -= packet.size
            self.emptied(port, packet.prio)

    def on_drop(self, packet, was, reason):
        if self.sim.policy is self and was == QUEUED:
            self.emptied(packet.out, packet.prio)

    def port_fields(self, port):
        deficit = self.deficit[port]
        return [self.current[port], deficit[1], deficit[2], deficit[3]]
