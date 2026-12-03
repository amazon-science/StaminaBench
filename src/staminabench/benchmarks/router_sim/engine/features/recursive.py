"""Recursive routes: a ROUTE key `via` makes the route recursive: it has no port of its own, and a packet that takes
it goes to the port of the via route, the route that the via address takes at that moment, leaving out recursive
routes. By parameters the via route is found by the lookup rule or by the longest network, and a recursive route
whose via gives no port is left out of the routes of the packet or drops it."""

from ..core_names import address_text, matches, packet_name, parse_address
from ..feature import Feature
from .pbr import to_port

NO_PORT = "-"  # the port of a recursive route, which names no port of the router
NOVIA = "NOVIA"


class Recursive(Feature):
    NAME = "recursive"
    ROUTE_KEYS = ("via",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.via = {}  # recursive route -> its via address

    def on_route(self, route, fields):
        if "via" in fields:
            self.via[route] = parse_address(fields["via"])
        else:
            self.via.pop(route, None)

    def on_step(self, step):
        # A recursive route goes to no port. Its port stays the one that its ROUTE_SET event named until the end of
        # the commands step, so that every feature's on_route sees the port of the event; no route is looked up
        # before the forwarding step.
        if step == "COMMANDS":
            for route in self.via:
                route.port = NO_PORT

    def via_port(self, route, packet):
        """The port that the via of the recursive `route` gives `packet` at this moment, or None."""
        sim = self.sim
        address = self.via[route]
        routes = [r for r in sim.routes if r not in self.via and matches(address, r.net, r.length)
                  and all(f.usable_route(r, packet) for f in sim.features)]
        if not routes:
            return None
        if self.params["resolve"] == "LONGEST":
            target = max(routes, key=lambda r: r.length)
        else:  # RULE
            target = sim.lookup_rule.choose(routes, packet)
        return sim.port(target.port)  # None for a null route

    def usable_route(self, route, packet):
        return route not in self.via or self.params["miss"] == "DROP" or self.via_port(route, packet) is not None

    def route_instead(self, packet, route):
        if route not in self.via:
            return False
        sim = self.sim
        port = self.via_port(route, packet)
        if port is None:
            sim.drop(packet, NOVIA)
            return True
        sim.emit("VIA", packet_name(packet), port.name)
        to_port(sim, packet, route, port)
        return True

    def route_fields(self, route):
        return [address_text(self.via[route]) if route in self.via else "-"]
