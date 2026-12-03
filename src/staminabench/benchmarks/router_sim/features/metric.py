"""Route metrics (see engine/features/metric.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import rule_in_force


class MetricDef(FeatureDef):
    NAME = "metric"
    TITLE = "Route metrics"
    LOOKUPS = ("METRIC",)
    ADDED = ("Routes now have metrics, the key `metric` of ROUTE commands, and the new lookup rule `METRIC` uses "
             "them")

    def sample_params(self, spec, rnd):
        return {"tie": rnd.choice(("LONGEST", "NEWEST")), "load": rnd.choice(("NONE", "QUEUE"))}

    def param_changes(self, spec, p, rnd):
        tie = "NEWEST" if p["tie"] == "LONGEST" else "LONGEST"
        load = "QUEUE" if p["load"] == "NONE" else "NONE"
        return [
            ParamChange("tie", tie, "Of routes of equal cost, the lookup rule `METRIC` now takes the newest"
                        if tie == "NEWEST" else
                        "Of routes of equal cost, the lookup rule `METRIC` now takes the one with the longest network"),
            ParamChange("load", load, "The cost of a route now counts the packets in the queue of its port"
                        if load == "QUEUE" else "The cost of a route is now its metric alone"),
        ]

    def cost_text(self, spec, p) -> str:
        if p["load"] == "NONE":
            return "The cost of a route is its metric."
        ecmp = (" Only the queue of the port of the route counts, not the queue of its second port (see Equal-cost "
                "paths)." if spec.has("ecmp") else "")
        null = (" A null route has no queue, so its cost is its metric (see Null routes)." if spec.has("blackhole")
                else "")
        return ("The cost of a route is its metric plus the number of packets in the queue of its port at the moment "
                "of the lookup. A packet that the port is sending is not in its queue, and the forwarding of the "
                "packets before it in the same forwarding step counts." + ecmp + null)

    def section(self, spec, p):
        null = (" A NULL command sets the metric of its route in the same way, from its own key `metric` (see Null "
                "routes)." if spec.has("blackhole") else "")
        return "\n\n".join([
            "A route has a metric, a number. A ROUTE command that takes effect sets the metric of its route to the "
            "value of its key `metric`, or to 1 when it has no key `metric`, both when it creates the route and when "
            "it changes the route. A ROUTE command that names a port that the router lacks changes nothing." + null,
            self.cost_text(spec, p) + " Costs decide the route of a packet only under the lookup rule `METRIC`. "
            + rule_in_force(spec, "lookup", "METRIC", "The metrics only show in the report."),
        ])

    def lookup_text(self, spec, p):
        if p["tie"] == "LONGEST":
            tie = ("Of routes with the same smallest cost, it takes the one with the longest network. Two routes "
                   "whose networks have the same length and that one address matches have the same network, so they "
                   "are one route and there is no further tie.")
        else:
            tie = ("Of routes with the same smallest cost, it takes the one with the largest number, the newest of "
                   "them.")
        return ("The lookup rule is `METRIC`: the packet takes the route with the smallest cost (see Route "
                "metrics). " + tie)

    def route_keys(self, spec, p):
        which = "a ROUTE or NULL command" if spec.has("blackhole") else "a ROUTE command"
        return [("metric=<number>", f"The `metric` of {which} is 1 or more.")]

    def route_report_fields(self, spec, p):
        return ["`<metric>` is the metric of the route at the end"]

    def route_tokens(self, gen, p, route, focus):
        if gen.chance(0.8 if focus else 0.4):
            return [f"metric={gen.rnd.choice((1, 1, 2, 2, 3, 4, 9))}"]
        return []
