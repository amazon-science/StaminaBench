"""Policing (see engine/features/police.py)."""

from staminabench.benchmarks.router_sim.features.acl import earlier_rules
from staminabench.benchmarks.router_sim.features.base import Event, FeatureDef, ParamChange

BURSTS = (500, 600, 800, 1000, 1200)
FILLS = (150, 200, 250, 300)


class PoliceDef(FeatureDef):
    NAME = "police"
    TITLE = "Policing"
    ADDED = "Each port now has a bucket of tokens that polices the packets that arrive on it"

    def sample_params(self, spec, rnd):
        return {"burst": rnd.choice(BURSTS), "fill": rnd.choice(FILLS), "exceed": rnd.choice(("DROP", "DEMOTE"))}

    def param_changes(self, spec, p, rnd):
        exceed = "DEMOTE" if p["exceed"] == "DROP" else "DROP"
        burst = rnd.choice([v for v in BURSTS if v != p["burst"]])
        fill = rnd.choice([v for v in FILLS if v != p["fill"]])
        return [
            ParamChange("exceed", exceed, "A packet of priority 1 or 2 that exceeds the bucket of its in port is now "
                                          "demoted to priority 3 instead of dropped" if exceed == "DEMOTE" else
                        "A packet that exceeds the bucket of its in port is now dropped, whatever its priority"),
            ParamChange("burst", burst, f"The bucket of a port now holds up to {burst} tokens instead of "
                                        f"{p['burst']}"),
            ParamChange("fill", fill, f"The bucket of a port now gains {fill} tokens per forwarding step instead of "
                                      f"{p['fill']}"),
        ]

    def exceed_text(self, spec, p) -> str:
        if p["exceed"] == "DROP":
            return ("A packet that exceeds the bucket is dropped with the reason `POLICED`: its route is not looked "
                    "up, and no route's hits grow.")
        ingress, current = "", ""
        if spec.ingress == "PRIORITY":
            ingress = "the ingress order of the later forwarding steps, "
            current = (" The ingress order of the current step was made at its start, so the demotion does not "
                       "change the place of the packet in it.")
        return ("A packet of priority 1 or 2 that exceeds the bucket is demoted: its priority becomes 3, the "
                "simulator writes `DEMOTED <packet>`, and the packet goes on without taking tokens. From then on, "
                f"every rule that looks at the priority of the packet uses its new priority, such as {ingress}the "
                f"drop rule and the scheduling policy.{current} A packet of priority 3 that exceeds the "
                "bucket is dropped with the reason `POLICED`: its route is not looked up, and no route's hits grow.")

    def section(self, spec, p):
        burst, fill = p["burst"], p["fill"]
        fills = (f"Each port has a bucket of tokens for the packets whose in port it is. At tick 0 the bucket of "
                 f"every port holds {burst} tokens. At the start of every forwarding step, before the step takes a "
                 f"packet, the bucket of every port gains {fill} tokens, up to {burst}: a bucket that would then "
                 f"hold more than {burst} tokens holds {burst}.")
        if spec.has("linkdown"):
            fills += " This happens whatever the state of the port, also when it is `DOWN`."
        check = " ".join([
            "When the forwarding step takes a packet, before its route is looked up, the router compares the size "
            "of the packet with the tokens of the bucket of its in port. When the size is at most the tokens, the "
            "tokens go down by the size, and the packet goes on. Otherwise the packet exceeds the bucket, and the "
            "tokens do not change.", self.exceed_text(spec, p)])
        notes = ["Every packet that the step takes is checked in the same way, against the bucket of its in port, "
                 "whether a PACKET command or the router created it."]
        earlier = earlier_rules(spec, self.NAME, "a packet that {them} drops is not checked and takes no tokens.")
        if earlier:
            notes.append(earlier)
        return "\n\n".join([fills, check, " ".join(notes)])

    def events(self, spec, p):
        if p["exceed"] == "DEMOTE":
            return [Event("DEMOTED", "packet", "The packet exceeded the bucket of its in port, and its priority "
                                               "became 3.")]
        return []

    def drop_reasons(self, spec, p):
        return [("POLICED", "it exceeded the bucket of its in port (see Policing)")]

    def forward_rules(self, spec, p):
        what = "dropped" if p["exceed"] == "DROP" else "demoted or dropped"
        return [f"A packet that exceeds the bucket of its in port is {what} before its route is looked up (see "
                "Policing)."]

    def step_notes(self, spec, p):
        return {"FORWARDING": ["First, the bucket of every port gains tokens (see Policing)."]}

    def port_report_fields(self, spec, p):
        return ["`<tokens>` is the number of tokens in the bucket of the port at the end"]

    def shape(self, gen, p, focus):
        """In focus, big packets, so that they exceed the buckets."""
        if focus:
            for k in gen.packets:
                if gen.chance(0.6):
                    k.size = gen.rnd.choice((400, 500, 600, 700))
