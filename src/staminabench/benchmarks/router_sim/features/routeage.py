"""Route ages (see engine/features/routeage.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.pbr import ORDER
from staminabench.benchmarks.router_sim.features.unroute import route_keeps
from staminabench.benchmarks.router_sim.texts import and_list, rule_in_force

LIVES = (8, 10, 12, 15)


class RouteageDef(FeatureDef):
    NAME = "routeage"
    TITLE = "Route ages"
    LOOKUPS = ("RECENT",)
    ADDED = ("Routes now expire when they are not set again for a while, and the new lookup rule `RECENT` takes the "
             "route set most recently")
    RESTRICTS_ROUTES = True

    def sample_params(self, spec, rnd):
        return {"life": rnd.choice(LIVES), "refresh": rnd.choice(("SET", "USE"))}

    def param_changes(self, spec, p, rnd):
        life = rnd.choice([v for v in LIVES if v != p["life"]])
        refresh = "USE" if p["refresh"] == "SET" else "SET"
        return [
            ParamChange("life", life, f"A route now lives {life} ticks instead of {p['life']}"),
            ParamChange("refresh", refresh, "A route whose hits grow now lives on from that tick"
                        if refresh == "USE" else "The life of a route now counts only from its last `ROUTE_SET`"),
        ]

    def life_text(self, spec, p) -> str:
        life = p["life"]
        if p["refresh"] == "SET":
            start = ("The life of a route starts at its set tick, and the route lives for "
                     f"{life} ticks, whether packets take it or not.")
        else:
            start = ("The life of a route starts at its set tick or at the last tick at which its hits grew, "
                     f"whichever is later, and the route lives for {life} ticks from there. Only the moments at "
                     "which the hits of the route grow count, so a route that is found in another way, whose hits "
                     "do not grow, does not live longer for it.")
        expire = ("At the start of the forwarding step of tick t, before the step takes any packet, every route that "
                  f"is not expired and whose life started at tick t - {life} or before expires, one route after "
                  "another in route order: the simulator writes `ROUTE_EXPIRED <network>`, and the route is "
                  "expired.")
        if spec.has("arp"):
            expire += (" This happens after the resolutions that end at tick t end, and after the packets that they "
                       "let go asked to enter their queues (see Neighbor resolution)." if ORDER.index("arp") <
                       ORDER.index(self.NAME) else
                       " This happens before the resolutions that end at tick t end (see Neighbor resolution).")
        return start + " " + expire

    def section(self, spec, p):
        null = (" A NULL command writes a `ROUTE_SET` event too, so it sets the set tick of its route, and a null "
                "route lives and expires like any other route (see Null routes). A NULL command for the network of "
                "an expired route sets it again too: it is no longer expired, its set tick is t, and it is a null "
                "route." if spec.has("blackhole") else "")
        withdrawn = (" A withdrawn route lives and expires like any other route: its life goes on while it is "
                     "withdrawn, and when it ends, the route expires and is then both withdrawn and expired. A ROUTE "
                     "command for its network brings it back from both (see Route withdrawal)."
                     if spec.has("unroute") else "")
        return "\n\n".join([
            "Every route has a set tick: the tick of its last `ROUTE_SET` event. Every ROUTE command that takes "
            "effect writes one, when it creates the route, when it changes its port and when the route already "
            "went to the port of the command. A ROUTE command that writes `ROUTE_FAILED` changes no set tick."
            + null,
            self.life_text(spec, p),
            f"An expired route stays in the table with {and_list(route_keeps(spec))}, but it is not a route of "
            "any packet: the forwarding step never finds it, and its hits do not grow. A ROUTE command that takes "
            "effect for the network of an expired route sets it again: it is no longer expired, its set tick is t, "
            "and it goes to the port of the command as usual. A route that expires moves and drops no packet: the "
            "packets that took it before stay as they are." + withdrawn,
            "The set ticks decide the route of a packet only under the lookup rule `RECENT`. "
            + rule_in_force(spec, "lookup", "RECENT", "The set ticks only show in the report, but routes expire all "
                            "the same."),
        ])

    def lookup_text(self, spec, p):
        return ("The lookup rule is `RECENT`: the packet takes the route with the largest set tick, the one set most "
                "recently (see Route ages). Of routes with the same set tick, it takes the one with the longest "
                "network. Two routes whose networks have the same length and that one address matches have the "
                "same network, so they are one route and there is no further tie.")

    def events(self, spec, p):
        return [Event("ROUTE_EXPIRED", "network", "The route to the network expired, as its life ended.")]

    def route_rules(self, spec, p):
        return ["An expired route is not a route of any packet (see Route ages)."]

    def step_notes(self, spec, p):
        return {"FORWARDING": ["First, before the step takes any packet, the routes whose life ended expire (see "
                               "Route ages)."]}

    def route_report_fields(self, spec, p):
        return ["`<set>` is the set tick of the route at the end",
                "`<expired>` is the number of times that the route expired"]

    def shape(self, gen, p, focus):
        """Routes set again later, some of them to the same port, so that set ticks differ and some routes live on;
        in focus more of them."""
        from staminabench.benchmarks.router_sim.sessions import RouteCmd  # sessions imports the registry
        rnd = gen.rnd
        for _ in range(rnd.randint(2, 4) if focus else rnd.choice((0, 1, 1, 2))):
            route = rnd.choice(gen.routes)
            port = route.port if gen.chance(0.5) else gen.port()
            gen.routes.append(RouteCmd(rnd.randint(3, 14), route.net, route.length, port))
        gen.routes.sort(key=lambda r: r.tick)
        if focus:
            return
        # Outside focus, every network is set again to its port before its life ends, so that few packets lose their
        # route.
        refresh = p["life"] - 1
        last = {(r.net, r.length): r for r in gen.routes if r.tick <= refresh}
        gen.routes += [RouteCmd(refresh, r.net, r.length, r.port) for r in last.values() if r.tick < refresh]
        gen.routes.sort(key=lambda r: r.tick)
