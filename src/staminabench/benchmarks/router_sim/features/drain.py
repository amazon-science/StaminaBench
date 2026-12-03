"""Draining (see engine/features/drain.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list


class DrainDef(FeatureDef):
    NAME = "drain"
    TITLE = "Draining"
    ADDED = "A port can now be drained with DRAIN commands and brought back with RESUME commands"
    RESTRICTS_ROUTES = True

    def sample_params(self, spec, rnd):
        return {"routes": rnd.choice(("DROP", "AVOID"))}

    def param_changes(self, spec, p, rnd):
        return [ParamChange("routes", "AVOID" if p["routes"] == "DROP" else "DROP",
                            "Routes to a draining port are now left out of the lookup" if p["routes"] == "DROP"
                            else "Routes to a draining port are now kept, and the packets that take them are "
                                 "dropped")]

    def routes_text(self, spec, p) -> str:
        if p["routes"] == "DROP":
            return ("Routes to a draining port stay routes of the packets: a packet that takes such a route asks to "
                    "enter the queue of the port, and so it is dropped with the reason `DRAINED`, after the hits of "
                    "the route grew.")
        return ("A packet does not take a route whose port is draining (see Routes): when the forwarding step looks "
                "up the route of a packet, the routes to ports that are draining at that moment, `OFF` ones "
                "included, are left out of its routes, so that it may take another route, or have none. So a packet "
                "is dropped with the reason `DRAINED` only when a rule of another section makes it ask to enter the "
                "queue of a draining port without taking a route to that port" + self.other_ways(spec) + ".")

    def other_ways(self, spec) -> str:
        """The rules of other sections that can make a packet ask to enter the queue of a draining port when the
        routes to draining ports are left out."""
        ways = [words for name, words in (
            ("ecmp", "a packet that goes to the second port of its route (see Equal-cost paths)"),
            ("spill", "a packet that spills (see Overflow ports)"),
            ("arp", "a packet that was parked on the port before it began to drain (see Neighbor resolution)"),
            ("mirror", "a copy (see Port mirroring)"),
            ("multicast", "a packet that goes to the member ports of its group or one of its replicas (see Groups)"),
            ("pbr", "a packet that a policy route sends to the port (see Policy routes)"),
            ("pinning", "a packet that a pin sends to the port (see Flow pinning)"))
            if spec.has(name)]
        return f", such as {and_list(ways, 'or')}" if ways else ""

    def section(self, spec, p):
        parts = [
            "A port is draining from the `DRAIN` command that names it until the `RESUME` command that names it "
            "next. A `DRAIN` command makes the port that it names draining, when the router has that port and the "
            "port is not draining, whatever the state of the port: the simulator writes `DRAIN <port>`. A draining "
            "port keeps its state: when it is `BUSY`, it goes on sending its packet, and it sends the packets of "
            "its queue as usual. A `RESUME` command brings back the port that it names, when that port is "
            "draining: the simulator writes `RESUMED <port>`, the port is no longer draining, and when it is `OFF` "
            "it becomes `IDLE`; in any other state it keeps its state. When the router lacks the port, or a "
            "`DRAIN` command names a port that is draining, or a `RESUME` command names a port that is not "
            "draining, the command does nothing but write `DRAIN_FAILED <port>`, with the port of the command.",
            "No packet enters the queue of a draining port: a packet that asks to enter the queue of a draining "
            "port is dropped with the reason `DRAINED` before the room of the queue is checked, so no packet of the "
            "queue is pushed out for it, and that port is its out port. " + self.routes_text(spec, p) + " Packets that "
            "arrive on a draining port wait in the ingress queue as usual.",
            "At the end of the sending step, after every port took its turn, every draining port that is `IDLE` and "
            "whose queue is empty turns off, one port after another in port order: the simulator writes `OFF "
            "<port>`, and the port enters the state `OFF`. A port that is `OFF` is still draining. It sends no "
            "packet, as it is not `IDLE`, and its queue stays empty. So a `DRAIN` command for a port that is `IDLE` "
            "with an empty queue turns it `OFF` at the end of the sending step of the same tick.",
        ]
        if spec.has("gap"):
            parts.append("A draining port that is `GAP` is not `IDLE` (see Gaps): it turns `OFF` only at the end of "
                         "a sending step after its gap ended.")
        if spec.has("sleep"):
            if spec.param("sleep", "wake_on") == "QUEUE":
                wakes = ("No packet enters the queue of a draining port, so a draining port that is `ASLEEP` does not "
                         "wake while it is draining.")
            else:
                wakes = ("A draining port that is `ASLEEP` wakes as Sleeping ports says when it is the out port of a "
                         "packet whose route the forwarding step found, also when that packet is then dropped with "
                         "the reason `DRAINED`.")
            parts.append("A draining port that is `ASLEEP` or `WAKING` is not `IDLE` (see Sleeping ports): it turns "
                         f"`OFF` only at the end of a sending step after it woke and its wake ended. {wakes} A port "
                         "that is `OFF` is not `IDLE`, so it never falls asleep.")
        if spec.has("noise") and spec.param("noise", "retry") == "RESEND":
            parts.append("A packet that a draining port loses on its link and that is queued again (see Noisy "
                         "links) does not ask to enter the queue, so it is not dropped with the reason `DRAINED`: "
                         "the port sends it again.")
        if spec.has("linkdown"):
            parts.append("A draining port may go `DOWN` and come back (see Link failures), and it stays draining: "
                         "a `DOWN` command for a port that is `OFF` takes its link down, and the port is `DOWN`. "
                         "When an `UP` command makes a draining port `IDLE` and its queue is empty, it turns `OFF` "
                         "again at the end of the next sending step. A `RESUME` command for a port that is `DOWN` "
                         "makes it no longer draining, and the port stays `DOWN`.")
        return "\n\n".join(parts)

    def commands(self, spec, p):
        return ["`DRAIN at=<tick> port=<port>`: the port is drained (see Draining).",
                "`RESUME at=<tick> port=<port>`: the port is no longer drained (see Draining)."]

    def events(self, spec, p):
        return [Event("DRAIN", "port", "A DRAIN command made the port draining."),
                Event("OFF", "port", "The draining port turned off."),
                Event("RESUMED", "port", "A RESUME command brought the port back."),
                Event("DRAIN_FAILED", "port", "A DRAIN or RESUME command could not take effect.")]

    def drop_reasons(self, spec, p):
        return [("DRAINED", "its out port is draining (see Draining)")]

    def port_states(self, spec, p):
        return [("OFF", "it is drained and sends no packet (see Draining)")]

    def route_rules(self, spec, p):
        if p["routes"] == "AVOID":
            return ["A packet may not take a route whose port is draining (see Draining)."]
        return []

    def queue_rules(self, spec, p):
        return ["The queue of a draining port takes no packet (see Draining)."]

    def step_notes(self, spec, p):
        return {"SENDING": ["Then draining ports that are `IDLE` with an empty queue turn `OFF` (see Draining)."]}

    def port_report_fields(self, spec, p):
        return ["`<off>` is the number of tally steps in which the port was `OFF`"]

    def extra_commands(self, gen, p, focus):
        commands = []
        for _ in range(gen.rnd.randint(1, 3) if focus else gen.rnd.choice((0, 0, 1))):
            port = gen.port()
            tick = gen.rnd.randint(0, min(16, gen.end - 1))
            commands.append((tick, f"DRAIN at={tick} port={port}"))
            if gen.chance(0.7):
                back = min(gen.end - 1, tick + gen.rnd.randint(1, 8))
                commands.append((back, f"RESUME at={back} port={port if gen.chance(0.85) else gen.port()}"))
        return commands
