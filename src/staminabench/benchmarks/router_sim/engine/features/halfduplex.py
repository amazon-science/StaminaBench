"""Half duplex: a port cannot receive while it is BUSY. A packet whose PACKET command takes effect while its in port is
BUSY is dropped with the reason COLLISION (DROP), or is deferred into the receive buffer of the port (DEFER) and
arrives at the start of a later commands step, when the port is no longer BUSY."""

from ..core_names import BUSY, WAITING, packet_name
from ..feature import Feature

DEFERRED = "DEFERRED"
COLLISION = "COLLISION"


class Halfduplex(Feature):
    NAME = "halfduplex"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.buffer = {port: [] for port in sim.ports}  # port -> its deferred packets, the oldest first
        self.collided = {port: 0 for port in sim.ports}
        self.deferred = {port: 0 for port in sim.ports}

    def arrive_instead(self, packet):
        sim = self.sim
        port = sim.port(packet.port_in)
        if port is None or (port.state != BUSY and not self.buffer[port]):
            return False
        if self.params["mode"] == "DROP" or len(self.buffer[port]) >= self.params["hold"]:
            self.collided[port] += 1
            sim.drop(packet, COLLISION)
            return True
        packet.state = DEFERRED
        self.buffer[port].append(packet)
        self.deferred[port] += 1
        sim.emit("DEFER", packet_name(packet), port.name)
        return True

    def before_step(self, step):
        if step != "COMMANDS":
            return
        for port in self.sim.ports:
            if port.state == BUSY:
                continue
            buffer = self.buffer[port]
            n = len(buffer) if self.params["release"] == "ALL" else 1
            for packet in buffer[:n]:
                buffer.remove(packet)
                packet.state = WAITING
                self.sim.arrive(packet)

    def port_fields(self, port):
        return [self.collided[port], self.deferred[port]]
