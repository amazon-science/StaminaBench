"""Route metrics: a ROUTE key `metric`, and the lookup rule METRIC, which takes the route of the smallest cost (its
metric, plus the packets queued at its port by a parameter), ties broken by a parameter."""

from ..feature import Feature


class Metric(Feature):
    NAME = "metric"
    ROUTE_KEYS = ("metric",)
    LOOKUPS = ("METRIC",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.metric = {}  # route -> its metric

    def on_route(self, route, fields):
        self.metric[route] = int(fields.get("metric", 1))

    def cost(self, route):
        port = self.sim.port(route.port)  # None for a null route, which has no queue
        if self.params["load"] == "QUEUE" and port is not None:
            return self.metric[route] + len(port.queue)
        return self.metric[route]

    def choose(self, routes, packet):
        if self.params["tie"] == "LONGEST":
            return min(routes, key=lambda r: (self.cost(r), -r.length))
        return min(routes, key=lambda r: (self.cost(r), -r.number))  # NEWEST

    def route_fields(self, route):
        return [self.metric[route]]
