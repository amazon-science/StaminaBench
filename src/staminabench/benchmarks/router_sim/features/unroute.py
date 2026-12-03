"""Route withdrawal (see engine/features/unroute.py)."""

from dataclasses import replace

from staminabench.benchmarks.router_sim.engine.core_names import net_text
from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list


def route_keeps(spec):
    """What a route that is not a route of any packet for a while, withdrawn or expired, keeps."""
    kept = ["its number", "its port"] + [words for name, words in (
        ("metric", "its metric (see Route metrics)"), ("ecmp", "its second port (see Equal-cost paths)"),
        ("spill", "its spill port (see Overflow ports)"), ("tunnel", "its tunnel (see Tunnels)"),
        ("recursive", "its via address (see Recursive routes)")) if spec.has(name)]
    kept.append("its hits")
    if any(spec.has(name) for name in ("ecmp", "tunnel", "routeage", "damping", "routelog")):
        kept.append("the other counts of its ROUTE line in the report")
    return kept


class UnrouteDef(FeatureDef):
    NAME = "unroute"
    TITLE = "Route withdrawal"
    ADDED = "Routes can now be withdrawn, with UNROUTE commands"
    RESTRICTS_ROUTES = True

    def sample_params(self, spec, rnd):
        return {"queued": rnd.choice(("KEEP", "PURGE"))}

    def param_changes(self, spec, p, rnd):
        if p["queued"] == "KEEP":
            return [ParamChange("queued", "PURGE", "The queued packets whose route is withdrawn are now dropped")]
        return [ParamChange("queued", "KEEP", "The queued packets whose route is withdrawn now stay queued")]

    def queued_text(self, spec, p) -> str:
        if p["queued"] == "PURGE":
            routeless = [words for name, words in (
                ("mirror", "a copy (see Port mirroring)"),
                ("multicast", "a packet that every forwarding step that took it sent to the member ports of its group"),
                ("multicast", "a replica (see Groups)"),
                ("fragment", "a fragment (see Fragmentation)")) if spec.has(name)]
            never = (" A packet for which the forwarding step never found a route, such as "
                     f"{and_list(routeless, 'or')}, has no route, so a withdrawal never drops it"
                     + (", while the packet that fragments were split from keeps its route" if spec.has("fragment")
                        else "") + "." if routeless else "")
            later = (", for example when it sends the packet to the member ports of its group (see Groups)"
                     if spec.has("multicast") else "")
            return ("Right after that event, every `QUEUED` packet whose route is that route is dropped with the "
                    "reason `WITHDRAWN`, one by one in queue order, whatever queue it is in. The route of a packet is "
                    "the route that the forwarding step found for it, the last time it found one. When a later "
                    f"forwarding step finds no route for a packet that has one{later}, its route stays the one found "
                    "before." + never + " A "
                    "packet whose route is that route and that is in any other state, such as a packet that a port is "
                    "sending, is not dropped, and nothing else happens to it.")
        return ("The packets whose route is that route are not touched: those that are `QUEUED` stay queued and are "
                "sent as usual, and so are those that a port is sending.")

    def section(self, spec, p):
        null = (" A NULL command for the network of a withdrawn route brings it back too, as a null route (see Null "
                "routes)." if spec.has("blackhole") else "")
        return "\n\n".join([
            "An `UNROUTE` command withdraws the route that has its network, when there is one and it is not "
            "withdrawn already: the route is withdrawn, and the simulator writes `ROUTE_GONE <network>`. "
            + self.queued_text(spec, p) + " When no route has the network of the command, or its route is withdrawn "
            "already, the command does nothing but write `UNROUTE_FAILED <network>`, with the network of the "
            "command.",
            f"A withdrawn route stays in the table with {and_list(route_keeps(spec))}, but it is not a route of "
            "any packet: the forwarding step never finds it, and its hits do not grow. A ROUTE command that takes "
            "effect for the network of a withdrawn route brings the route back: it is no longer withdrawn, it goes "
            "to the port of the command and keeps its number and its hits, and the simulator writes `ROUTE_SET "
            "<network> <port>` as usual. A ROUTE command that names a port that the router lacks changes nothing, "
            "so a withdrawn route stays withdrawn then." + null,
        ])

    def commands(self, spec, p):
        return ["`UNROUTE at=<tick> net=<network>`: the route to the network is withdrawn (see Route withdrawal)."]

    def workload_notes(self, spec, p):
        return ["In the network of an UNROUTE command too, every bit of the address after the first bits, as many as "
                "its length, is 0."]

    def events(self, spec, p):
        return [Event("ROUTE_GONE", "network", "An UNROUTE command withdrew the route to the network."),
                Event("UNROUTE_FAILED", "network", "An UNROUTE command named a network that has no route, or whose "
                                                   "route is withdrawn already.")]

    def drop_reasons(self, spec, p):
        if p["queued"] == "PURGE":
            return [("WITHDRAWN", "its route was withdrawn while it was queued (see Route withdrawal)")]
        return []

    def route_rules(self, spec, p):
        return ["A withdrawn route is not a route of any packet (see Route withdrawal)."]

    def route_report_fields(self, spec, p):
        return ["`<state>` is `GONE` when the route is withdrawn at the end, else `ACTIVE`"]

    # ------------------------------------------------------------------
    # Workloads
    # ------------------------------------------------------------------

    def shape(self, gen, p, focus):
        """Routes that come back: in focus, a later ROUTE command for a route of tick 0, which an UNROUTE before it
        may withdraw."""
        if not focus:
            return
        for _ in range(gen.rnd.randint(1, 2)):
            first = gen.rnd.choice([r for r in gen.routes if r.tick == 0])
            gen.routes.append(replace(first, tick=gen.rnd.randint(6, 16), port=gen.port(), tokens=[]))
        gen.routes.sort(key=lambda r: r.tick)

    def extra_commands(self, gen, p, focus):
        rnd = gen.rnd
        n = rnd.randint(2, 4) if focus else rnd.choice((0, 0, 1))
        commands = []
        for _ in range(n):
            if gen.chance(0.85):
                route = rnd.choice(gen.routes)
                net = route.text()
            else:
                net = net_text(*rnd.choice(gen.nets))
            if gen.bursts and gen.chance(0.7):
                tick = min(gen.end - 1, rnd.choice(gen.bursts) + rnd.randint(0, 2))
            else:
                tick = rnd.randint(0, min(gen.end - 1, 16))
            commands.append((tick, f"UNROUTE at={tick} net={net}"))
        return commands
