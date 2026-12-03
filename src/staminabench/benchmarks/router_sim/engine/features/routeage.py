"""Route ages: a route remembers the tick of its last ROUTE_SET. The lookup rule RECENT takes the route set most
recently, and a route whose life ended (counted from its last ROUTE_SET, or by a parameter from the last tick at
which its hits grew too) expires at the start of the forwarding step, until a ROUTE command sets it again."""

from ..feature import Feature


class Routeage(Feature):
    NAME = "routeage"
    LOOKUPS = ("RECENT",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.set_at = {}  # route -> the tick of its last ROUTE_SET
        self.used_at = {}  # route -> the last tick at which its hits grew
        self.hits = {}  # route -> its hits at the end of the last forwarding step
        self.expired = set()
        self.expiries = {}  # route -> times it expired

    def on_route(self, route, fields):
        self.set_at[route] = self.sim.t
        self.expired.discard(route)

    def choose(self, routes, packet):
        return max(routes, key=lambda r: (self.set_at[r], r.length, r.number))

    def usable_route(self, route, packet):
        return route not in self.expired

    def life_start(self, route):
        if self.params["refresh"] == "USE":
            return max(self.set_at[route], self.used_at.get(route, 0))
        return self.set_at[route]

    def before_step(self, step):
        if step != "FORWARDING":
            return
        sim = self.sim
        for route in sim.routes:
            if route not in self.expired and sim.t >= self.life_start(route) + self.params["life"]:
                self.expired.add(route)
                self.expiries[route] = self.expiries.get(route, 0) + 1
                sim.emit("ROUTE_EXPIRED", route.text())

    def on_step(self, step):
        if step != "FORWARDING":
            return
        for route in self.sim.routes:
            if route.hits != self.hits.get(route, 0):
                self.hits[route] = route.hits
                self.used_at[route] = self.sim.t

    def route_fields(self, route):
        return [self.set_at[route], self.expiries.get(route, 0)]
