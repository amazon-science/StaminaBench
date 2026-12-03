"""Equal-cost paths: a ROUTE key `alt` gives a route a second port, and a packet that takes the route goes to one of
its two ports, by a hash of its addresses or by the bytes of their queues."""

from ..feature import Feature
from .linkdown import DOWN


def octet_sum(address):
    return sum((address >> shift) & 255 for shift in (24, 16, 8, 0))


def avoided(sim, port):
    """Whether linkdown is on with AVOID and `port` is DOWN: then no packet goes to it as a second or spill port."""
    linkdown = sim.feature("linkdown")
    return linkdown is not None and linkdown.params["routes"] == "AVOID" and port.state == DOWN


class Ecmp(Feature):
    NAME = "ecmp"
    ROUTE_KEYS = ("alt",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.second = {}  # route -> the name of its second port, for routes that have one
        self.alts = {}  # route -> packets that the pick sent to its second port

    def on_route(self, route, fields):
        alt = fields.get("alt")
        if alt is None or self.sim.port(alt) is None or alt == route.port:
            self.second.pop(route, None)
        else:
            self.second[route] = alt

    def out_port(self, packet, route, port):
        if route not in self.second:
            return port
        second = self.sim.port(self.second[route])
        if avoided(self.sim, second):
            return port
        if self.params["pick"] == "HASH":
            to_second = (octet_sum(packet.src) + octet_sum(packet.dst)) % 2 == 1
        else:  # LEAST
            to_second = self.sim.queue_bytes(second) < self.sim.queue_bytes(port)
        if not to_second:
            return port
        self.alts[route] = self.alts.get(route, 0) + 1
        return second

    def route_fields(self, route):
        return [self.second.get(route, "-"), self.alts.get(route, 0)]
