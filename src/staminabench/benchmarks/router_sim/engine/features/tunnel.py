"""Tunnels: a ROUTE key `tunnel` gives a route a tunnel of some bytes; a packet that takes the route grows by them
once its out port is found, unless it would grow beyond a limit: then, by a parameter, it is dropped or goes on
unwrapped."""

from ..core_names import packet_name
from ..feature import Feature


class Tunnel(Feature):
    NAME = "tunnel"
    ROUTE_KEYS = ("tunnel",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.tunnel = {}  # route -> the bytes of its tunnel, for routes that have one
        self.wrapped = {}  # route -> packets that it wrapped

    def on_route(self, route, fields):
        if "tunnel" in fields:
            self.tunnel[route] = int(fields["tunnel"])
        else:
            self.tunnel.pop(route, None)

    def out_port(self, packet, route, port):
        extra = self.tunnel.get(route)
        if extra is None:
            return port
        if packet.size + extra > self.params["max"]:
            if self.params["over"] == "RAW":
                return port
            packet.out = port
            self.sim.drop(packet, "OVERSIZE")
            return None
        packet.size += extra
        self.wrapped[route] = self.wrapped.get(route, 0) + 1
        self.sim.emit("WRAP", packet_name(packet), packet.size)
        return port

    def packet_fields(self, packet):
        return [packet.size]

    def route_fields(self, route):
        return [self.tunnel.get(route, "-"), self.wrapped.get(route, 0)]
