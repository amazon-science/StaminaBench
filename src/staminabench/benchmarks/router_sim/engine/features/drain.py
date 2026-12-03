"""Draining: a DRAIN command stops new packets from entering the queue of a port, which goes on sending its queue
and then turns OFF; RESUME brings it back. By a parameter, routes to a draining port are kept or left out."""

from ..core_names import IDLE
from ..feature import Feature

OFF = "OFF"


class Drain(Feature):
    NAME = "drain"
    COMMANDS = ("DRAIN", "RESUME")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.draining = set()  # ports that are draining, OFF ones included
        self.off = {}  # port -> tally steps in which it was OFF

    def command(self, name, fields):
        sim = self.sim
        port = sim.port(fields["port"])
        if port is None or (name == "DRAIN") == (port in self.draining):
            sim.emit("DRAIN_FAILED", fields["port"])
            return
        if name == "DRAIN":
            self.draining.add(port)
            sim.emit("DRAIN", port.name)
            return
        self.draining.remove(port)
        if port.state == OFF:
            port.state = IDLE
        sim.emit("RESUMED", port.name)

    def refuse(self, port, packet):
        return "DRAINED" if port in self.draining else None

    def usable_route(self, route, packet):
        return self.params["routes"] == "DROP" or self.sim.port(route.port) not in self.draining

    def on_step(self, step):
        if step == "SENDING":
            for port in self.sim.ports:
                if port in self.draining and port.state == IDLE and not port.queue:
                    port.state = OFF
                    self.sim.emit("OFF", port.name)
        elif step == "TALLY":
            for port in self.sim.ports:
                if port.state == OFF:
                    self.off[port] = self.off.get(port, 0) + 1

    def port_fields(self, port):
        return [self.off.get(port, 0)]
