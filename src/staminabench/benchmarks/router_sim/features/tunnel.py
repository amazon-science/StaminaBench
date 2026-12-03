"""Tunnels (see engine/features/tunnel.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange

MAXES = (300, 400, 500)


class TunnelDef(FeatureDef):
    NAME = "tunnel"
    TITLE = "Tunnels"
    ADDED = "A route can now have a tunnel, the key `tunnel` of ROUTE commands, which makes its packets larger"

    def sample_params(self, spec, rnd):
        return {"max": rnd.choice(MAXES), "over": rnd.choice(("DROP", "RAW"))}

    def param_changes(self, spec, p, rnd):
        over = "RAW" if p["over"] == "DROP" else "DROP"
        most = rnd.choice([m for m in MAXES if m != p["max"]])
        return [
            ParamChange("over", over, "A packet that a tunnel would make too large now goes on unwrapped"
                        if over == "RAW" else "A packet that a tunnel would make too large is now dropped"),
            ParamChange("max", most, f"A tunnel now wraps packets up to a size of {most} bytes instead of "
                                     f"{p['max']}"),
        ]

    def over_text(self, p) -> str:
        if p["over"] == "DROP":
            return ("it is dropped with the reason `OVERSIZE`, with that out port, and it does not ask to enter the "
                    "queue.")
        return ("it is not wrapped: it keeps its size, no event is written for it, and it asks to enter the queue of "
                "its out port as usual.")

    def section(self, spec, p):
        notes = []
        null = (" A NULL command leaves its route with no tunnel, and a packet that takes a null route is dropped "
                "before the tunnel would act (see Null routes)." if spec.has("blackhole") else "")
        if spec.has("fragment"):
            notes.append("The MTU of its out port applies to the new size (see Fragmentation).")
        if spec.has("multicast"):
            notes.append("A packet that goes to the member ports of its group takes no route, so neither it nor its "
                         "replicas are wrapped (see Groups).")
        if spec.has("mirror"):
            notes.append("A copy takes no route, so it is never wrapped: it has the size that the packet it copies "
                         "has at that moment (see Port mirroring).")
        return "\n\n".join([
            "A route can have a tunnel of a number of bytes. When a ROUTE command takes effect and the router has "
            "its port, the route of its network gets a tunnel of `tunnel` bytes when the command has the key "
            "`tunnel`, and no tunnel when it has not. This holds for a new route and for a route whose port the "
            "command changes. A ROUTE command that names a port that the router lacks changes nothing. The packets "
            "that a route wrapped before keep their sizes when its tunnel changes." + null,
            "When the route that the forwarding step found for a packet has a tunnel of k bytes, the tunnel acts "
            "once the hits of the route grew and the out port of the packet is known, after the rules of the "
            "sections above this one on the out port, and before the packet asks to enter the queue of its out port. When the size "
            f"of the packet plus k is at most {p['max']}, the packet is wrapped: its size grows by k, and the "
            "simulator writes `WRAP <packet> <size>`, with its new size. When its size plus k is larger than "
            f"{p['max']}, " + self.over_text(p),
            " ".join(["A wrapped packet has its new size from then on, for every rule: the room and the bytes of the "
                      "queues, the remaining ticks of the port that sends it, the bytes of the PORT lines of the "
                      "report and the rules of other sections."] + notes),
        ])

    def route_keys(self, spec, p):
        return [("tunnel=<bytes>", "The `tunnel` of a ROUTE command can be any number.")]

    def events(self, spec, p):
        return [Event("WRAP", "packet, size", "The packet was wrapped by the tunnel of its route; the size is its new "
                                              "size.")]

    def drop_reasons(self, spec, p):
        if p["over"] == "DROP":
            return [("OVERSIZE", f"the tunnel of its route would have made it larger than {p['max']} bytes (see "
                                 "Tunnels)")]
        return []

    def route_rules(self, spec, p):
        return ["A route can also have a tunnel, which ROUTE commands set (see Tunnels)."]

    def out_rules(self, spec, p):
        dropped = ", or dropped," if p["over"] == "DROP" else ""
        return [f"When the route has a tunnel, the packet may then be wrapped{dropped} before it asks to enter a "
                "queue (see Tunnels)."]

    def packet_report_fields(self, spec, p):
        return ["`<size>` is the size of the packet at the end"]

    def route_report_fields(self, spec, p):
        return ["`<tunnel>` is the bytes of the tunnel of the route at the end, or `-` when it has none",
                "`<wrapped>` is the number of packets that the route wrapped"]

    def route_tokens(self, gen, p, route, focus):
        if gen.chance(0.5 if focus else 0.2):
            return [f"tunnel={gen.rnd.choice((20, 24, 40, 50, 60))}"]
        return []
