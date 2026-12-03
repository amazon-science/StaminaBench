"""Link failures (see engine/features/linkdown.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list, created_waiting


def created_text(spec) -> str:
    """The sentence on the packets that the router creates with an in port that is DOWN, or "" when none."""
    made = created_waiting(spec)
    if not made:
        return ""
    return (f" The router may create {and_list(made, 'or')} with an in port that is `DOWN`: such a packet did not "
            "arrive, so it is not dropped, and it waits and is forwarded as usual.")


class LinkdownDef(FeatureDef):
    NAME = "linkdown"
    TITLE = "Link failures"
    ADDED = "The link of a port can now go down and come back, with DOWN and UP commands"
    RESTRICTS_ROUTES = True

    def sample_params(self, spec, rnd):
        return {"queue": rnd.choice(("FLUSH", "KEEP")), "routes": rnd.choice(("AVOID", "KEEP"))}

    def param_changes(self, spec, p, rnd):
        queue = "KEEP" if p["queue"] == "FLUSH" else "FLUSH"
        routes = "KEEP" if p["routes"] == "AVOID" else "AVOID"
        return [
            ParamChange("queue", queue, "The queued packets of a port whose link goes down are now dropped"
                        if queue == "FLUSH" else "The queued packets of a port whose link goes down now stay queued"),
            ParamChange("routes", routes, "A packet no longer takes a route to a port that is `DOWN`"
                        if routes == "AVOID" else "A packet now takes its routes whatever the state of their ports"),
        ]

    def queue_text(self, spec, p) -> str:
        if p["queue"] == "FLUSH":
            return ("Then the packets of its queue are dropped with the reason `DOWN`, one by one in queue order.")
        return ("The packets of its queue stay queued, and the port sends them once it is `IDLE` again"
                + self.partner_text(spec) + ".")

    def partner_text(self, spec) -> str:
        """The clause on the partner of a port in a bundle, which may send the packets of its queue meanwhile."""
        return ", unless its partner takes them first (see Link bundles)" if spec.has("lag") else ""

    def down_queue_text(self, spec, p) -> str:
        """FLUSH: what happens to the queue of a port while it is DOWN."""
        if p["routes"] == "KEEP":
            return "the packets that enter its queue while it is `DOWN` stay queued."
        ways = [words for name, words in (
            ("mirror", "a copy whose mirror port it is (see Port mirroring)"),
            ("pbr", "a packet that a policy route sends to it (see Policy routes)")) if spec.has(name)
            and (name != "pbr" or spec.param("pbr", "down") == "USE")]
        if ways:
            return (f"a packet that enters its queue while it is `DOWN`, as {and_list(ways, 'or')} can, stays "
                    "queued.")
        return "its queue stays empty while it is `DOWN`, as no packet goes to a port that is `DOWN`."

    def routes_text(self, spec, p) -> str:
        if p["routes"] == "AVOID":
            return ("A packet does not take a route whose port is `DOWN` (see Routes): when the forwarding step "
                    "looks up the route of a packet, the routes to ports that are `DOWN` at that moment are left out "
                    "of its routes, so that it may take another route, or have none.")
        return ("A packet takes its routes whatever the states of their ports: a packet whose out port is `DOWN` is "
                "forwarded as usual, with every rule of the Forwarding section on its out port (see Forwarding), "
                "then it asks to enter the queue of the port (see Queues) and waits there until the port is `IDLE` "
                "again, unless it is dropped" + self.partner_text(spec).replace("them", "it") + ".")

    def section(self, spec, p):
        return "\n\n".join([
            "A `DOWN` command takes the link of the port that it names down, when the router has that port and the "
            "port is not `DOWN`: the simulator writes `LINK_DOWN <port>`. Right after that event, when the port was "
            "`BUSY`, the packet that it was sending is dropped with the reason `DOWN`. " + self.queue_text(spec, p)
            + " Then the port enters the "
            "state `DOWN`. An `UP` command brings the link of the port that it names back, when that port is "
            "`DOWN`: the simulator writes `LINK_UP <port>`, and the port becomes `IDLE`. When the router lacks the "
            "port, or a `DOWN` command names a port that is `DOWN`, or an `UP` command names a port that is not "
            "`DOWN`, the command does nothing but write `LINK_FAILED <port>`, with the port of the command.",
            "A port that is `DOWN` sends no packet: it is not `IDLE`, so the sending step passes it over, and "
            + (self.down_queue_text(spec, p) if p["queue"] == "FLUSH" else "its queue keeps its packets.")
            + " A packet that arrives on a port that is `DOWN` is dropped right after its `ARRIVE` event, with the "
            "reason `DOWN`. A packet that is `WAITING` when the link of its in port goes "
            "down stays `WAITING` and is forwarded as usual." + created_text(spec) + " " + self.routes_text(spec, p),
        ])

    def commands(self, spec, p):
        return ["`DOWN at=<tick> port=<port>`: the link of the port goes down (see Link failures).",
                "`UP at=<tick> port=<port>`: the link of the port comes back (see Link failures)."]

    def events(self, spec, p):
        return [Event("LINK_DOWN", "port", "The link of the port went down."),
                Event("LINK_UP", "port", "The link of the port came back."),
                Event("LINK_FAILED", "port", "A DOWN or UP command could not take effect.")]

    def drop_reasons(self, spec, p):
        if p["queue"] == "FLUSH":
            return [("DOWN", "it arrived on a port that is `DOWN`, or it was queued at or being sent by a port whose "
                             "link went down (see Link failures)")]
        return [("DOWN", "it arrived on a port that is `DOWN`, or it was being sent by a port whose link went down "
                         "(see Link failures)")]

    def port_states(self, spec, p):
        return [("DOWN", "its link is down (see Link failures)")]

    def packet_rules(self, spec, p):
        return ["A packet that arrives on a port that is `DOWN` is dropped (see Link failures)."]

    def route_rules(self, spec, p):
        if p["routes"] == "AVOID":
            return ["A packet may not take a route whose port is `DOWN` (see Link failures)."]
        return []

    def port_report_fields(self, spec, p):
        return ["`<down>` is the number of tally steps in which the port was `DOWN`"]

    def extra_commands(self, gen, p, focus):
        commands = []
        n = gen.rnd.randint(1, 3) if focus else gen.rnd.choice((0, 0, 0, 1))
        for _ in range(n):
            port = gen.port()
            tick = gen.rnd.randint(0, min(18, gen.end - 1))
            commands.append((tick, f"DOWN at={tick} port={port}"))
            if gen.chance(0.8 if focus else 0.95):
                up = min(gen.end - 1, tick + gen.rnd.randint(1, 8 if focus else 4))
                commands.append((up, f"UP at={up} port={port if gen.chance(0.9) else gen.port()}"))
        return commands
