"""Route withdrawal: an UNROUTE command withdraws a route, which no packet takes until a ROUTE (or NULL) command for
its network brings it back; by a parameter, the queued packets that took it are dropped."""

from ..core_names import QUEUED, net_text, parse_net
from ..feature import Feature


class Unroute(Feature):
    NAME = "unroute"
    COMMANDS = ("UNROUTE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.gone = set()  # the withdrawn routes
        self.took = {}  # packet -> the route that the forwarding step found for it last

    def command(self, name, fields):
        sim = self.sim
        net, length = parse_net(fields["net"])
        route = sim.route_by_net.get((net, length))
        if route is None or route in self.gone:
            sim.emit("UNROUTE_FAILED", net_text(net, length))
            return
        self.gone.add(route)
        sim.emit("ROUTE_GONE", route.text())
        if self.params["queued"] == "PURGE":
            purged = [p for p, r in self.took.items() if r is route and p.state == QUEUED]
            for packet in sorted(purged, key=lambda p: p.seq):
                sim.drop(packet, "WITHDRAWN")

    def on_route(self, route, fields):
        self.gone.discard(route)

    def usable_route(self, route, packet):
        return route not in self.gone

    def route_instead(self, packet, route):
        self.took[packet] = route
        return False

    def route_fields(self, route):
        return ["GONE" if route in self.gone else "ACTIVE"]
