"""Route log: the sets of every route, its ROUTE_SET events (every one, ALL, or by a parameter only those that create
it or give it another port, MOVES), with ROUTE fields for their number, the tick of the last one and the hits since
it, and a ROUTES line with the sets and the ROUTE_FAILED events of the run."""

from ..feature import Feature


class Routelog(Feature):
    NAME = "routelog"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.port = {}  # route -> its port right after its last ROUTE_SET event
        self.sets = {}  # route -> its sets
        self.tick = {}  # route -> the tick of its last set
        self.base = {}  # route -> its hits at its last set

    def on_route(self, route, fields):
        moved = self.port.get(route) != route.port  # also when the event created the route
        self.port[route] = route.port
        if self.params["count"] == "MOVES" and not moved:
            return
        self.sets[route] = self.sets.get(route, 0) + 1
        self.tick[route] = self.sim.t
        self.base[route] = route.hits

    def route_fields(self, route):
        return [self.sets[route], self.tick[route], route.hits - self.base[route]]

    def report(self):
        failed = sum(1 for event in self.sim.events if event.split()[1] == "ROUTE_FAILED")
        return [f"ROUTES {sum(self.sets.values())} {failed}"]
