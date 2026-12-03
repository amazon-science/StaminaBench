"""Route log (see engine/features/routelog.py)."""

from staminabench.benchmarks.router_sim.engine.core_names import PORT_NAMES
from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list

LINE = "`ROUTES <sets> <failed>`"
# (feature, what else its key lets a ROUTE command change, its section)
KEYS = (("metric", "its metric", "Route metrics"), ("ecmp", "its second port", "Equal-cost paths"),
        ("spill", "its spill port", "Overflow ports"), ("tunnel", "its tunnel", "Tunnels"))


class RoutelogDef(FeatureDef):
    NAME = "routelog"
    TITLE = "Route log"
    ADDED = ("The report now logs the sets of every route: ROUTE fields with their number, the tick of the last one "
             "and the hits since it, and a ROUTES line")

    def sample_params(self, spec, rnd):
        return {"count": rnd.choice(("ALL", "MOVES"))}

    def param_changes(self, spec, p, rnd):
        if p["count"] == "ALL":
            return [ParamChange("count", "MOVES", "A ROUTE_SET event is now a set of its route only when it creates "
                                                  "the route or gives it another port")]
        return [ParamChange("count", "ALL", "Every ROUTE_SET event is now a set of its route, also one that gives "
                                            "the route the port that it had already")]

    def count_text(self, spec, p) -> str:
        if p["count"] == "ALL":
            text = ("Every `ROUTE_SET` event of a route is a set of the route: the event that created the route, and "
                    "every later one, also one that names the port that the route had already.")
            if spec.has("blackhole"):
                text += (" The `ROUTE_SET` events of NULL commands are sets too, also one for a route that was null "
                         "already (see Null routes).")
            if spec.has("unroute"):
                text += (" The `ROUTE_SET` event of a ROUTE command that brings back a withdrawn route is a set like "
                         "any other (see Route withdrawal).")
            return text
        text = ("A `ROUTE_SET` event of a route is a set of the route when it created the route, or when the port "
                "that it names is not the port that the route had right before the command. A `ROUTE_SET` event that "
                "names the port that the route had already is written as usual, but it is not a set and changes "
                "nothing in the route log. Only the port counts, whatever else the command changes in the route")
        keys = [(what, title) for name, what, title in KEYS if spec.has(name)]
        if keys:
            text += (", such as " + and_list([what for what, _ in keys], "or") + " (see "
                     + and_list([title for _, title in keys]) + ")")
        text += "."
        if spec.has("blackhole"):
            text += (" The port of a null route is `null`, the port that the `ROUTE_SET` event of a NULL command names "
                     "(see Null routes): a NULL command for a route that was null already is not a set, and a ROUTE "
                     "command for a null route is a set.")
        if spec.has("unroute"):
            text += (" A withdrawn route keeps its port (see Route withdrawal), so a ROUTE command that brings it back "
                     "is a set only when it names another port than the port that the route had when it was "
                     "withdrawn.")
        if spec.has("recursive"):
            text += (" A recursive route goes to no port (see Recursive routes), so for it the port that it had right "
                     "before the command is the port that its last `ROUTE_SET` event named.")
        return text

    def section(self, spec, p):
        other = (" An `UNROUTE` command writes no `ROUTE_SET` event, so it is not a set (see Route withdrawal)."
                 if spec.has("unroute") else "")
        failed = (" `UNROUTE_FAILED` events do not count in failed (see Route withdrawal)." if spec.has("unroute")
                  else "")
        return "\n\n".join([
            "The route log counts the sets of every route, which happen in the commands step. " + self.count_text(
                spec, p) + other,
            "Of every route, the route log keeps its sets, the number of its sets in the run; its last set, the tick "
            "of the last of its sets; and its fresh hits, the number of times that its hits grew after the last of "
            "its sets. As every route was created by a `ROUTE_SET` event, which is always a set, every route has a "
            "last set. The hits of routes grow only in the forwarding step, so the hits that a route gets in the "
            "forwarding step of the tick of its last set count in its fresh hits. A set does not change the hits of "
            "its route: they keep counting the whole run.",
            f"The report has the line {LINE}, where sets is the number of sets of all routes in the run and failed "
            "the number of `ROUTE_FAILED` events of the run." + failed,
        ])

    def route_report_fields(self, spec, p):
        return ["`<sets>` is the number of sets of the route (see Route log)",
                "`<lastset>` is the last set of the route (see Route log)",
                "`<fresh>` is the fresh hits of the route (see Route log)"]

    def report_lines(self, spec, p):
        return [f"{LINE}, where sets is the number of sets of all routes and failed the number of `ROUTE_FAILED` "
                "events (see Route log)."]

    def shape(self, gen, p, focus):
        """Later ROUTE commands for the networks of earlier ones, half of them with the port that they had, and in
        focus one that names a port that the router lacks."""
        from staminabench.benchmarks.router_sim.sessions import RouteCmd  # sessions imports the registry
        n = gen.rnd.randint(2, 4) if focus else gen.rnd.choice((0, 0, 1))
        for _ in range(n):
            if not gen.routes:
                break
            route = gen.rnd.choice(gen.routes)
            if route.tick >= 16:
                continue
            tick = gen.rnd.randint(route.tick + 1, 16)
            port = route.port if gen.chance(0.5) else gen.port()
            gen.routes.append(RouteCmd(tick, route.net, route.length, port))
        if focus and len(gen.ports) < len(PORT_NAMES) and gen.chance(0.5):
            net, length = gen.rnd.choice(gen.nets)
            gen.routes.append(RouteCmd(gen.rnd.randint(0, 16), net, length, PORT_NAMES[len(gen.ports)]))
        gen.routes.sort(key=lambda r: r.tick)
