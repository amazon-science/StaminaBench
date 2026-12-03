"""Backpressure: once the route of a packet is found, when the queue of its out port holds `high` bytes or more, the
packet is held: it stays waiting in the ingress queue. By parameters a held packet uses its slot of the step or gives
it back, and held packets keep their place in the ingress order, are taken first or are taken last."""

from ..core_names import packet_name
from ..feature import Feature


class Backpressure(Feature):
    NAME = "backpressure"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.held = {}  # packet -> times it was held

    def ingress_first(self, packet):
        order = self.params["order"]
        if order == "KEEP":
            return 0
        return 0 if (packet in self.held) == (order == "FIRST") else 1

    def out_port(self, packet, route, port):
        sim = self.sim
        if sim.queue_bytes(port) < self.params["high"]:
            return port
        self.held[packet] = self.held.get(packet, 0) + 1
        sim.emit("HELD", packet_name(packet), port.name)
        if self.params["slot"] == "FREE":
            sim.slots += 1
        return None

    def packet_fields(self, packet):
        return [self.held.get(packet, 0)]
