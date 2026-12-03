"""Hybrid scheduling: the scheduling policy HYBRID sends the packets of priority 1 first, then the priorities 2 and 3
take turns. Whatever the policy, every port has a turn, 2 at tick 0, which goes to the other of the two priorities when
the port begins to send a packet of the priority of its turn, and by a parameter also when it begins to send one of
the other priority (MOVE) or not (STAY)."""

from ..feature import Feature


class Hybrid(Feature):
    NAME = "hybrid"
    POLICIES = ("HYBRID",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.turn = {port: 2 for port in sim.ports}

    def rank(self, packets, port):
        order = (1, self.turn[port], 5 - self.turn[port])
        return sorted(packets, key=lambda p: (order.index(p.prio), p.seq))

    def on_send(self, port, packet):
        if packet.prio != 1 and (packet.prio == self.turn[port] or self.params["turn"] == "MOVE"):
            self.turn[port] = 5 - self.turn[port]

    def port_fields(self, port):
        return [self.turn[port]]
