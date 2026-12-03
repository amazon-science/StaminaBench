"""Early drops: each queue counts the packets that ask to enter it while its bytes are at least `min`, and every
`every`-th of them is dropped before the room is checked; an ECN-capable packet may be marked instead (see ecn)."""

from ..feature import Feature

EARLY = "EARLY"


class Red(Feature):
    NAME = "red"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {}  # port -> its count
        self.dropped = {}  # port -> packets dropped with the reason EARLY whose out port it is

    def refuse(self, port, packet):
        if self.params["exempt"] == "URGENT" and packet.prio == 1:
            return None
        if self.sim.queue_bytes(port) < self.params["min"]:
            self.count[port] = 0
            return None
        self.count[port] = self.count.get(port, 0) + 1
        if self.count[port] < self.params["every"]:
            return None
        self.count[port] = 0
        ecn = self.sim.feature("ecn")
        if ecn is not None and ecn.params["full"] == "MARK" and ecn.capable(packet):
            ecn.mark(packet)
            return None
        return EARLY

    def on_drop(self, packet, was, reason):
        if reason == EARLY:
            self.dropped[packet.out] = self.dropped.get(packet.out, 0) + 1

    def port_fields(self, port):
        return [self.dropped.get(port, 0)]
