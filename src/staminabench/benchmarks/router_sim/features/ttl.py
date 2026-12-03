"""Hop limits (see engine/features/ttl.py)."""

from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange


class TtlDef(FeatureDef):
    NAME = "ttl"
    TITLE = "Hop limits"
    ADDED = "Packets can now carry a hop limit, the key `ttl` of PACKET commands"

    def sample_params(self, spec, rnd):
        return {"reply": rnd.choice(("NONE", "SEND")), "rprio": rnd.choice((1, 3))}

    def param_changes(self, spec, p, rnd):
        changes = [ParamChange("reply", "SEND" if p["reply"] == "NONE" else "NONE",
                               "A packet dropped for its hop limit now gets a reply to its source"
                               if p["reply"] == "NONE" else "A packet dropped for its hop limit now gets no reply")]
        if p["reply"] == "SEND":
            changes.append(ParamChange("rprio", 4 - p["rprio"], f"Replies now have priority {4 - p['rprio']} "
                                                                f"instead of {p['rprio']}"))
        return changes

    def reply_text(self, p) -> str:
        if p["reply"] == "NONE":
            return "No reply is sent."
        return ("Right after the `DROP` event, the router creates a reply to the dropped packet: a new packet with "
                "the next number, whose in port is the in port of the dropped packet, whose source address is the "
                "destination address of the dropped packet and whose destination address is the source address of "
                f"the dropped packet, with a size of 64 bytes and the priority {p['rprio']}, and with no ttl. The "
                "simulator writes `REPLY <reply> <packet>`, with the reply and the dropped packet. No `ARRIVE` "
                "event is written for a reply, and it does not count as a packet that arrived on a port. The reply "
                "is `WAITING` in the ingress queue: it is not in the ingress order of the forwarding step that "
                "created it, which was made at the start of that step, so it is forwarded from the next "
                "forwarding step on, like any waiting packet.")

    def section(self, spec, p):
        return "\n\n".join([
            "A packet that a PACKET command with the key `ttl` creates has a ttl, its hop limit, which starts at the "
            "value of the key. Other packets have no ttl, and their ttl never changes. When the forwarding step "
            "takes a packet that has a ttl, before its route is looked up, its ttl goes down by 1. When its ttl is "
            "then 0, the packet is dropped with the reason `TTL`: its route is not looked up, and no route's hits "
            "grow. " + self.reply_text(p),
        ])

    def packet_keys(self, spec, p):
        return [("ttl=<number>", "The `ttl` of a PACKET command is 1 or more.")]

    def events(self, spec, p):
        if p["reply"] == "SEND":
            return [Event("REPLY", "packet, packet", "The router created the first packet as a reply to the second "
                                                     "one, which it dropped for its hop limit.")]
        return []

    def drop_reasons(self, spec, p):
        return [("TTL", "its ttl reached 0 in the forwarding step (see Hop limits)")]

    def packet_rules(self, spec, p):
        if p["reply"] == "SEND":
            return ["The router also creates packets as replies (see Hop limits)."]
        return []

    def forward_rules(self, spec, p):
        return ["A packet that has a ttl may be dropped before its route is looked up (see Hop limits)."]

    def packet_report_fields(self, spec, p):
        return ["`<ttl>` is the ttl of the packet at the end, or `-` when it has none"]

    def report_lines(self, spec, p):
        if p["reply"] == "SEND":
            return ["`TTL <dropped> <replies>`, where dropped is the number of packets dropped with the reason `TTL` "
                    "and replies the number of replies that the router created."]
        return ["`TTL <dropped> <replies>`, where dropped is the number of packets dropped with the reason `TTL` and "
                "replies is 0."]

    def packet_tokens(self, gen, p, packet, focus):
        if focus:
            return [f"ttl={gen.rnd.choice((1, 1, 2, 3, 5))}"] if gen.chance(0.8) else []
        return [f"ttl={gen.rnd.choice((1, 2, 3, 5, 5, 8, 8, 8))}"] if gen.chance(0.2) else []
