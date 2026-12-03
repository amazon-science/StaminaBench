"""Weighted round robin: the scheduling policy WRR. Every port has a turn, a priority and a count; a port sends up to
the weight of the priority of its turn in a row, then the next priority comes first. A packet of another priority
begins a new turn (NEW) or, while the turn has not reached its weight, leaves it unchanged (KEEP)."""

from ..feature import Feature
from .roundrobin import turn_order


class Wrr(Feature):
    NAME = "wrr"
    POLICIES = ("WRR",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.turn = {port: (1, 0) for port in sim.ports}  # port -> (priority of its turn, count), whatever the policy

    def weight(self, prio):
        return self.params[f"w{prio}"]

    def rank(self, packets, port):
        prio, count = self.turn[port]
        order = turn_order(prio if count < self.weight(prio) else prio % 3 + 1)
        return sorted(packets, key=lambda p: (order.index(p.prio), p.seq))

    def on_send(self, port, packet):
        prio, count = self.turn[port]
        if count < self.weight(prio):
            if packet.prio == prio:
                self.turn[port] = (prio, count + 1)
                return
            if self.params["other"] == "KEEP":
                return
        self.turn[port] = (packet.prio, 1)

    def port_fields(self, port):
        return list(self.turn[port])
