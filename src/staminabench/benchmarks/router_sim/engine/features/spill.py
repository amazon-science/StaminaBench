"""Overflow ports: a ROUTE key `spill` gives a route a spill port; a packet that does not fit the queue of its out port
goes to the spill port instead, only when it has room there or always, by a parameter."""

from ..core_names import packet_name
from ..feature import Feature
from .ecmp import avoided


class Spill(Feature):
    NAME = "spill"
    ROUTE_KEYS = ("spill",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.spill = {}  # route -> the name of its spill port, for routes that have one
        self.spilled = {}  # port -> packets that spilled to it

    def on_route(self, route, fields):
        name = fields.get("spill")
        if name is None or self.sim.port(name) is None:
            self.spill.pop(route, None)
        else:
            self.spill[route] = name

    def out_port(self, packet, route, port):
        sim = self.sim
        if route not in self.spill or self.spill[route] == port.name or packet.size <= sim.room(port, packet):
            return port
        target = sim.port(self.spill[route])
        if avoided(sim, target):
            return port
        if self.params["push"] == "ROOM" and packet.size > sim.room(target, packet):
            return port
        sim.emit("SPILL", packet_name(packet), target.name)
        self.spilled[target] = self.spilled.get(target, 0) + 1
        return target

    def port_fields(self, port):
        return [self.spilled.get(port, 0)]
