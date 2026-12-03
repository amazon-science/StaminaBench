"""Half duplex (see engine/features/halfduplex.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import and_list, packets_text


class HalfduplexDef(FeatureDef):
    NAME = "halfduplex"
    TITLE = "Half duplex"
    ADDED = "A port now cannot receive a packet while it is sending one"

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(("DROP", "DEFER", "DEFER")), "hold": rnd.choice((2, 3, 4)),
                "release": rnd.choice(("ALL", "ONE"))}

    def param_changes(self, spec, p, rnd):
        if p["mode"] == "DROP":
            return [ParamChange("mode", "DEFER", "A packet that comes to a busy port now waits in the receive buffer "
                                                 "of the port instead of being dropped")]
        hold = rnd.choice([v for v in (2, 3, 4) if v != p["hold"]])
        return [
            ParamChange("mode", "DROP", "A packet that comes to a busy port is now dropped at once"),
            ParamChange("hold", hold, f"The receive buffer of a port now holds up to {packets_text(hold)} instead "
                                      f"of {p['hold']}"),
            ParamChange("release", "ONE" if p["release"] == "ALL" else "ALL",
                        "A port now lets only one deferred packet arrive per tick"
                        if p["release"] == "ALL" else
                        "A port that is not busy now lets all its deferred packets arrive at once"),
        ]

    def created_text(self, spec) -> str:
        created = [text for name, key, value, text in (
            ("ttl", "reply", "SEND", "replies (see Hop limits)"),
            ("local", "echo", "ECHO", "echoes (see Local delivery)"),
            ("blackhole", "reply", "SEND", "unreachable replies (see Null routes)"),
            ("mirror", None, None, "copies (see Port mirroring)"), ("multicast", None, None, "replicas (see Groups)"),
            ("fragment", None, None, "fragments (see Fragmentation)"))
            if spec.has(name) and (key is None or spec.param(name, key) == value)]
        if not created:
            return ""
        return f" The packets that the router creates, the {and_list(created)}, are not concerned: no PACKET command " \
               "creates them."

    def drop_text(self, spec, p) -> str:
        return ("A port is half duplex: it cannot receive a packet while it is sending one. When a PACKET command takes "
                "effect, the router has its in port and that port is `BUSY`, the packet is created with the next "
                "number, as usual, but it does not arrive: no `ARRIVE` event is written for it, it does not count as a "
                "packet that arrived on the port, and it is dropped at once with the reason `COLLISION`, before any "
                "rule that acts right after an `ARRIVE` event, so that none of them sees it. It is created in the "
                "state `WAITING`, as any packet, but it is not in the ingress queue, and its drop writes `DROP "
                "<packet> COLLISION` as for any dropped packet. A PACKET command whose in "
                "port is in any other state, or that names a port that the router lacks, takes effect as the Packets "
                "section says." + self.created_text(spec))

    def defer_text(self, spec, p) -> str:
        hold = p["hold"]
        return (f"A port is half duplex: it cannot receive a packet while it is sending one. Each port has a receive "
                f"buffer, which holds up to {packets_text(hold)} and is empty at tick 0. When a PACKET command takes "
                "effect, the router has its in port, and that port is `BUSY` or its receive buffer holds a packet, "
                "the packet is created with the next number, as usual, but it does not arrive yet: no `ARRIVE` event "
                f"is written for it now. When the receive buffer holds fewer than {packets_text(hold)}, the packet is "
                "deferred: it enters the state `DEFERRED`, it goes last into the receive buffer of the port, and the "
                f"simulator writes `DEFER <packet> <port>`. When the receive buffer holds {packets_text(hold)}, the "
                "packet is dropped at once with the reason `COLLISION`, with no `ARRIVE` event: it is created in the "
                "state `WAITING`, as any packet, but it is not in the ingress queue, and its drop writes `DROP "
                "<packet> COLLISION` as for any dropped packet. A packet that is "
                "deferred or dropped this way is not seen by any rule that acts right after an `ARRIVE` event. A "
                "PACKET command whose in port is not `BUSY` and has an empty receive buffer, or that names a port "
                "that the router lacks, takes effect as the Packets section says." + self.created_text(spec))

    def release_text(self, spec, p) -> str:
        if p["release"] == "ALL":
            which = ("lets every packet of its receive buffer arrive, one after another in the order in which they "
                     "entered the buffer")
            rest = ""
        else:
            which = ("lets the first packet of its receive buffer arrive, the one that entered the buffer first, and "
                     "only that one")
            rest = " The other packets of the buffer stay in it, in their order, until a later commands step."
        down = (" A packet that arrives on a port that is `DOWN` this way is dropped with the reason `DOWN`, as any "
                "packet that arrives on a `DOWN` port (see Link failures)." if spec.has("linkdown") else "")
        return ("At the start of the commands step, before any command takes effect, the ports are taken one after "
                "another in port order, and every port that is not `BUSY` at that moment, whatever its other state, "
                f"{which}.{rest} Such a packet arrives then: it leaves the buffer and is `WAITING`, the simulator "
                "writes `ARRIVE <packet> <port> <address> <size>`, it counts as a packet that arrived on the port, and "
                "the rules that act right after an `ARRIVE` event act on it then, in their order, as for a packet "
                "whose PACKET command takes effect at that moment. The rules of this section do not check it again: "
                f"it arrives even when other packets stay in the buffer.{down} A port that is `BUSY` keeps its receive "
                "buffer as it is. So a "
                "packet that is deferred at tick t arrives at the earliest at the start of the commands step of tick "
                "t + 1. A deferred packet does not wait in the ingress queue: its wait does not grow while it is "
                "`DEFERRED`, and it keeps its number and its creation tick, the tick of its PACKET command. A packet "
                "that is still `DEFERRED` at the end stays so in the report.")

    def meetings(self, spec, p):
        defer = p["mode"] == "DEFER"
        texts = []
        if spec.has("linkdown"):
            text = ("A port that is `DOWN` is not `BUSY`: a PACKET command for it takes effect as usual, and its "
                    "packet is dropped with the reason `DOWN` right after its `ARRIVE` event (see Link failures)")
            if defer:
                text += (", unless its receive buffer holds a packet, as said above. When the link of a port goes down, "
                         "its deferred packets stay in its receive buffer")
            texts.append(text + ".")
        if spec.has("ingresscap"):
            if defer:
                texts.append("A deferred packet is not waiting, so it does not count as a waiting packet of its in "
                             "port (see Ingress limits) until it arrives; when it arrives, the ingress limit acts on "
                             "it as on any packet that arrives.")
            else:
                texts.append("A packet dropped with the reason `COLLISION` never arrives, so the ingress limit (see "
                             "Ingress limits) never acts on it, and it never makes another packet be dropped.")
        if spec.has("ratelimit"):
            if defer:
                texts.append("The source limits (see Source limits) check a deferred packet at its `ARRIVE` event, "
                             "as a packet that arrives at the tick of that event, and a packet dropped with the reason "
                             "`COLLISION` never arrives, so it never counts toward them.")
            else:
                texts.append("A packet dropped with the reason `COLLISION` never arrives, so it never counts toward "
                             "the source limits (see Source limits).")
        return texts

    def section(self, spec, p):
        if p["mode"] == "DROP":
            parts = [self.drop_text(spec, p)]
        else:
            parts = [self.defer_text(spec, p), self.release_text(spec, p)]
        meetings = self.meetings(spec, p)
        if meetings:
            parts.append(" ".join(meetings))
        return "\n\n".join(parts)

    def events(self, spec, p):
        if p["mode"] == "DEFER":
            return [Event("DEFER", "packet, port", "The packet came to the port while it was busy or held deferred "
                                                   "packets, and waits in its receive buffer (see Half duplex).")]
        return []

    def states(self, spec, p):
        if p["mode"] == "DEFER":
            return [("DEFERRED", "it waits in the receive buffer of its in port and has not arrived yet (see Half "
                                 "duplex)")]
        return []

    def drop_reasons(self, spec, p):
        if p["mode"] == "DEFER":
            return [("COLLISION", "its in port was busy or held other deferred packets, and its receive buffer was "
                                  "full (see Half duplex)")]
        return [("COLLISION", "its in port was busy when its PACKET command took effect (see Half duplex)")]

    def packet_rules(self, spec, p):
        if p["mode"] == "DEFER":
            return ["A packet whose in port is `BUSY`, or holds deferred packets, when its PACKET command takes effect "
                    "does not arrive then: no `ARRIVE` event is written for it then (see Half duplex)."]
        return ["A packet whose in port is `BUSY` when its PACKET command takes effect does not arrive: no `ARRIVE` "
                "event is written for it (see Half duplex)."]

    def step_notes(self, spec, p):
        if p["mode"] == "DEFER":
            return {"COMMANDS": ["First, before any command takes effect, deferred packets arrive (see Half duplex)."]}
        return {}

    def port_report_fields(self, spec, p):
        deferred = ("`<deferred>` is the number of `DEFER` events of the port" if p["mode"] == "DEFER" else
                    "`<deferred>` is 0, as no packet is deferred")
        return ["`<collided>` is the number of packets dropped with the reason `COLLISION` whose in port is the port",
                deferred]

    def shape(self, gen, p, focus):
        """In focus, packets arrive on the ports that the routes go to, so that they come to busy ports."""
        ports = sorted({r.port for r in gen.routes if r.port in gen.ports})
        if not focus or not ports:
            return
        for k in gen.packets:
            if gen.chance(0.6):
                k.port = gen.rnd.choice(ports)
