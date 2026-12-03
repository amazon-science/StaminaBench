"""Weighted fair queueing: the scheduling policy WFQ. Whatever the policy, a packet that enters the queue of a port
gets a finish tag: the larger of the virtual time of the port and the tag of the last packet of its source (SOURCE)
or flow (FLOW) that entered that queue, plus its size times the weight of its priority; the virtual time of a port is
the tag of the packet that it began to send last. WFQ sends the smallest tag first, ties by queue order."""

from ..feature import Feature

WEIGHTS = {"SCALED": {1: 1, 2: 2, 3: 4}, "EQUAL": {1: 1, 2: 1, 3: 1}}


class Wfq(Feature):
    NAME = "wfq"
    POLICIES = ("WFQ",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.vtime = {port: 0 for port in sim.ports}
        self.last = {}  # (port, source or flow) -> the tag of its last packet that entered the queue of the port
        self.tag = {}  # packet -> its tag, once it entered a queue

    def key(self, packet):
        return packet.src if self.params["key"] == "SOURCE" else (packet.src, packet.dst)

    def on_queue(self, packet):
        port = packet.out
        key = (port, self.key(packet))
        weight = WEIGHTS[self.params["weights"]][packet.prio]
        self.tag[packet] = max(self.vtime[port], self.last.get(key, 0)) + packet.size * weight
        self.last[key] = self.tag[packet]

    def rank(self, packets, port):
        return sorted(packets, key=lambda p: (self.tag[p], p.seq))

    def on_send(self, port, packet):
        self.vtime[port] = self.tag[packet]

    def packet_fields(self, packet):
        return [self.tag.get(packet, "-")]

    def port_fields(self, port):
        return [self.vtime[port]]
