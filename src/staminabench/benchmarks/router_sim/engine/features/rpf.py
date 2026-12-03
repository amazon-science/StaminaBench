"""Source checks: when the forwarding step takes a packet, before its route is looked up, the router looks up the
route of its source address as if it were a destination (by a parameter leaving out routes of length 0); a packet
whose source has no route, or by a parameter whose source route goes to another port than its in port, is
dropped."""

from ..core_names import matches
from ..feature import Feature


class Rpf(Feature):
    NAME = "rpf"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.spoofed = {}  # port -> packets dropped SPOOFED whose in port it is

    def source_route(self, packet):
        """The route that `packet` would take if its destination were its source address; its hits do not grow."""
        sim = self.sim
        routes = [r for r in sim.routes if matches(packet.src, r.net, r.length)
                  and (r.length > 0 or self.params["default"] == "USE")
                  and all(f.usable_route(r, packet) for f in sim.features)]
        return sim.lookup_rule.choose(routes, packet) if routes else None

    def forward_instead(self, packet):
        route = self.source_route(packet)
        if route is not None and (self.params["mode"] == "LOOSE" or route.port == packet.port_in):
            return False
        self.sim.drop(packet, "SPOOFED")
        port = self.sim.port(packet.port_in)
        self.spoofed[port] = self.spoofed.get(port, 0) + 1
        return True

    def port_fields(self, port):
        return [self.spoofed.get(port, 0)]
