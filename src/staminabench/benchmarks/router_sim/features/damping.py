"""Route damping (see engine/features/damping.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.pbr import ORDER
from staminabench.benchmarks.router_sim.texts import ticks_text

WINDOWS = (5, 6, 8, 10)
HOLDS = (3, 4, 5, 6)
ORDINALS = {2: "second", 3: "third"}


class DampingDef(FeatureDef):
    NAME = "damping"
    TITLE = "Route damping"
    ADDED = "A route that changes too often is now suppressed for a while, and no packet takes it then"
    RESTRICTS_ROUTES = True

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice((2, 3)), "window": rnd.choice(WINDOWS), "hold": rnd.choice(HOLDS),
                "count": rnd.choice(("CHANGE", "ANY")), "again": rnd.choice(("EXTEND", "KEEP"))}

    def param_changes(self, spec, p, rnd):
        window = rnd.choice([v for v in WINDOWS if v != p["window"]])
        hold = rnd.choice([v for v in HOLDS if v != p["hold"]])
        count = "ANY" if p["count"] == "CHANGE" else "CHANGE"
        again = "KEEP" if p["again"] == "EXTEND" else "EXTEND"
        return [
            ParamChange("limit", 5 - p["limit"], f"A route is now suppressed at its {ORDINALS[5 - p['limit']]} "
                                                 f"flap within the window instead of its {ORDINALS[p['limit']]}"),
            ParamChange("window", window, f"The flaps of a route now count within {window} ticks instead of "
                                          f"{p['window']}"),
            ParamChange("hold", hold, f"A suppressed route is now reused {hold} ticks after it was suppressed "
                                      f"instead of {p['hold']}"),
            ParamChange("count", count, "Every `ROUTE_SET` of an existing route now counts as a flap, also one "
                                        "that names the same port" if count == "ANY" else
                        "A `ROUTE_SET` now counts as a flap only when it names another port than the one before"),
            ParamChange("again", again, "A flap of a suppressed route now changes nothing about its suppression"
                        if again == "KEEP" else "A flap of a suppressed route now suppresses it again from that "
                                                "tick"),
        ]

    def flap_text(self, spec, p) -> str:
        null = (" A NULL command writes `ROUTE_SET <network> null`, and `null` counts as a port here like any "
                "other (see Null routes)." if spec.has("blackhole") else "")
        if p["count"] == "CHANGE":
            return ("A route flaps when a `ROUTE_SET` event for it names another port than the `ROUTE_SET` event "
                    "for it before, the last one. The `ROUTE_SET` event that creates a route is not a flap, and "
                    "neither is one that names the same port as the last one." + null)
        return ("A route flaps at every `ROUTE_SET` event for it but the first one, the one that creates it, also "
                "when it names the same port as the last one." + null)

    def again_text(self, p) -> str:
        if p["again"] == "EXTEND":
            return ("A flap of a route that is suppressed suppresses it again at once: the simulator writes "
                    f"`SUPPRESSED <network> <tick>` again, with t + {p['hold']} as the new tick at which it is "
                    "reused, and this counts as one more time that the route was suppressed. A flap of a "
                    "suppressed route never counts toward a later suppression, and neither do the flaps from before "
                    "the suppression.")
        return ("A flap of a route that is suppressed counts in its flaps, but it changes nothing about its "
                "suppression: the route is still reused at the tick that its `SUPPRESSED` event gave, and the flap "
                "does not count toward a later suppression.")

    def section(self, spec, p):
        limit, window, hold = p["limit"], p["window"], p["hold"]
        reuse = ("At the start of the forwarding step of tick t, before the step takes any packet, every suppressed "
                 "route whose tick of reuse is t is reused, one route after another in route order: the simulator "
                 "writes `REUSED <network>`, and the route is no longer suppressed.")
        before, after = [], []
        if spec.has("routeage"):
            before.append("the routes whose life ended expired (see Route ages)")
        if spec.has("arp"):
            (before if ORDER.index("arp") < ORDER.index(self.NAME) else after).append(
                "the resolutions that end at tick t end (see Neighbor resolution)")
        if before:
            reuse += " This happens after " + " and after ".join(before) + "."
        if after:
            reuse += " It happens before " + " and before ".join(after) + "."
        return "\n\n".join([
            self.flap_text(spec, p) + " A ROUTE command that writes `ROUTE_FAILED` is not a flap.",
            f"When a route that is not suppressed flaps at tick t, the simulator counts its flaps at ticks "
            f"t - {window - 1} to t that came after it was last suppressed, this one included. When there are "
            f"{limit} or more, the route is "
            "suppressed, right after the `ROUTE_SET` event: the simulator writes `SUPPRESSED <network> <tick>`, "
            f"with the tick at which it is reused, t + {hold}. Its flaps from before then no longer count toward a "
            "later suppression. " + self.again_text(p),
            "A suppressed route stays in the table, and the `ROUTE_SET` events for it change its port as usual, but "
            "it is not a route of any packet until it is reused: the forwarding step never finds it, and its hits "
            "do not grow. A route that is suppressed moves and drops no packet: the packets that took it before "
            f"stay as they are. {reuse} So a route that is suppressed at tick t is no route of a packet in the "
            f"forwarding steps of the {ticks_text(hold)} from tick t on, unless it is suppressed again.",
        ])

    def events(self, spec, p):
        return [Event("SUPPRESSED", "network, tick", "The route to the network flapped too often and is suppressed "
                                                     "until the tick."),
                Event("REUSED", "network", "The suppressed route to the network is a route of packets again.")]

    def route_rules(self, spec, p):
        return ["A suppressed route is not a route of any packet (see Route damping)."]

    def step_notes(self, spec, p):
        return {"FORWARDING": ["First, before the step takes any packet, the suppressed routes whose hold ended "
                               "are reused (see Route damping)."]}

    def route_report_fields(self, spec, p):
        return ["`<flaps>` is the number of times that the route flapped",
                "`<suppressed>` is the number of `SUPPRESSED` events of the route"]

    def shape(self, gen, p, focus):
        """Routes that flap: later ROUTE commands for one or two networks, a few ticks apart; in focus more."""
        from staminabench.benchmarks.router_sim.sessions import RouteCmd  # sessions imports the registry
        rnd = gen.rnd
        for _ in range(rnd.randint(1, 2) if focus else rnd.choice((0, 0, 1))):
            route = rnd.choice(gen.routes)
            tick = rnd.randint(1, 8)
            for _ in range(rnd.randint(2, 4)):
                tick += rnd.randint(0, 3)
                port = route.port if gen.chance(0.25) else gen.port()
                gen.routes.append(RouteCmd(min(tick, 16), route.net, route.length, port))
        gen.routes.sort(key=lambda r: r.tick)
