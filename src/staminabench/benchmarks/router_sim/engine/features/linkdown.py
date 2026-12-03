"""Link failures: DOWN and UP commands take a port's link down and bring it back; a port that is DOWN sends nothing,
and its packets are dropped or kept by parameters."""

from ..core_names import BUSY, IDLE, QUEUED
from ..feature import Feature

DOWN = "DOWN"


class Linkdown(Feature):
    NAME = "linkdown"
    COMMANDS = ("DOWN", "UP")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.down = {}  # port -> tally steps in which it was DOWN

    def command(self, name, fields):
        sim = self.sim
        port = sim.port(fields["port"])
        if port is None or (name == "DOWN") == (port.state == DOWN):
            sim.emit("LINK_FAILED", fields["port"])
            return
        if name == "UP":
            port.state = IDLE
            sim.emit("LINK_UP", port.name)
            return
        sim.emit("LINK_DOWN", port.name)
        if port.state == BUSY:
            sim.drop(port.packet, "DOWN")
        if self.params["queue"] == "FLUSH":
            for packet in sorted(port.queue, key=lambda k: k.seq):
                if packet.state == QUEUED:
                    sim.drop(packet, "DOWN")
        port.state = DOWN

    def on_arrive(self, packet):
        if self.sim.port(packet.port_in).state == DOWN:
            self.sim.drop(packet, "DOWN")

    def usable_route(self, route, packet):
        port = self.sim.port(route.port)  # None for a route to no port (a null route), which is never left out
        return self.params["routes"] == "KEEP" or port is None or port.state != DOWN

    def on_step(self, step):
        if step == "TALLY":
            for port in self.sim.ports:
                if port.state == DOWN:
                    self.down[port] = self.down.get(port, 0) + 1

    def port_fields(self, port):
        return [self.down.get(port, 0)]
