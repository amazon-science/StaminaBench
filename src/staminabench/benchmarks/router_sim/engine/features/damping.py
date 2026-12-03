"""Route damping: a route that flaps (a ROUTE_SET names another port than the one before it, or by a parameter any
ROUTE_SET of an existing route) `limit` times within `window` ticks is suppressed for `hold` ticks: no packet takes
it until it is reused at the start of a forwarding step. By a parameter, a flap while it is suppressed restarts its
hold or is ignored."""

from ..feature import Feature


class Damping(Feature):
    NAME = "damping"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.named = {}  # route -> the port that its last ROUTE_SET event named
        self.recent = {}  # route -> the ticks of its flaps since it was last suppressed
        self.until = {}  # suppressed route -> the tick at which it is reused
        self.flaps = {}  # route -> its flaps
        self.suppressions = {}  # route -> times suppressed

    def on_route(self, route, fields):
        before = self.named.get(route)
        self.named[route] = route.port
        if before is None or (self.params["count"] == "CHANGE" and before == route.port):
            return
        t = self.sim.t
        self.flaps[route] = self.flaps.get(route, 0) + 1
        if route in self.until:
            if self.params["again"] == "EXTEND":
                self.suppress(route)
            return
        recent = [s for s in self.recent.get(route, []) if s > t - self.params["window"]] + [t]
        if len(recent) >= self.params["limit"]:
            recent = []
            self.suppress(route)
        self.recent[route] = recent

    def suppress(self, route):
        sim = self.sim
        self.until[route] = sim.t + self.params["hold"]
        self.suppressions[route] = self.suppressions.get(route, 0) + 1
        sim.emit("SUPPRESSED", route.text(), self.until[route])

    def usable_route(self, route, packet):
        return route not in self.until

    def before_step(self, step):
        if step != "FORWARDING":
            return
        sim = self.sim
        for route in sim.routes:
            if route in self.until and self.until[route] <= sim.t:
                del self.until[route]
                sim.emit("REUSED", route.text())

    def route_fields(self, route):
        return [self.flaps.get(route, 0), self.suppressions.get(route, 0)]
