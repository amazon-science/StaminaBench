"""Packet limits: a queue holds at most `max` packets besides its room in bytes; by a parameter, the packet that its
port is sending counts too. A packet that would go over the limit does not fit, and the drop rule decides."""

from ..feature import Feature


class Qlimit(Feature):
    NAME = "qlimit"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.most = {}  # port -> the most packets that its queue held at any moment

    def fits(self, port, packet, victims):
        held = len(port.queue) - len(victims)
        if self.params["scope"] == "PORT" and port.packet is not None:
            held += 1
        return held < self.params["max"]

    def measure(self, port):
        self.most[port] = max(self.most.get(port, 0), len(port.queue))

    def on_queue(self, packet):
        self.measure(packet.out)

    def on_requeue(self, port, packet):
        self.measure(port)

    def port_fields(self, port):
        return [self.most.get(port, 0)]
