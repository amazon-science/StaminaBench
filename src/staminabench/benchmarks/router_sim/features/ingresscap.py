"""Ingress limits (see engine/features/ingresscap.py)."""

from staminabench.benchmarks.router_sim.features.arrival import arrival_place
from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange

LIMITS = (4, 5, 6)
DROPS = ("TAIL", "HEAD", "LOWEST")
DROP_SUMMARIES = {
    "TAIL": "A packet that arrives on a port at its ingress limit is now dropped itself",
    "HEAD": "A packet that arrives on a port at its ingress limit now makes the oldest waiting packet of that port be "
            "dropped instead",
    "LOWEST": "A packet that arrives on a port at its ingress limit now makes the waiting packet of that port with the "
              "lowest priority be dropped instead, when that priority is lower than its own",
}


class IngresscapDef(FeatureDef):
    NAME = "ingresscap"
    TITLE = "Ingress limits"
    ADDED = "The number of waiting packets of each in port is now limited"

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice(LIMITS), "drop": rnd.choice(DROPS)}

    def param_changes(self, spec, p, rnd):
        limit = rnd.choice([v for v in LIMITS if v != p["limit"]])
        changes = [ParamChange("limit", limit, f"The ingress limit of a port is now {limit} waiting packets instead "
                                               f"of {p['limit']}")]
        changes += [ParamChange("drop", drop, DROP_SUMMARIES[drop]) for drop in DROPS if drop != p["drop"]]
        return changes

    def drop_text(self, p) -> str:
        if p["drop"] == "TAIL":
            return "the packet that arrived is dropped with the reason `INGRESS`."
        if p["drop"] == "HEAD":
            return ("the waiting packet of that port with the smallest number is dropped with the reason `INGRESS`, "
                    "and the packet that arrived waits in the ingress queue. Only one packet is dropped for each "
                    "packet that arrives, whatever the number of waiting packets of the port.")
        return ("then when some waiting packets of that port have a lower priority than the packet that arrived, "
                "that is a larger priority number, one of them is dropped with the reason `INGRESS`: the one with "
                "the largest priority number, and of those with that priority the one with the largest number. The "
                "packet that arrived then waits in the ingress queue. When no waiting packet of that port has a lower "
                "priority than the packet that arrived, the packet that arrived is dropped with the reason "
                "`INGRESS`. Only one packet is dropped for each packet that arrives, whatever the number of waiting "
                "packets of the port.")

    def section(self, spec, p):
        created = ("A packet that the router creates has no `ARRIVE` event and is never checked: it waits whatever "
                   "the number of waiting packets of its in port, and from then on it counts as a waiting packet of "
                   f"its in port, so that a port may have more than {p['limit']} waiting packets.")
        if spec.has("arp"):
            created += " A packet that is `PARKED` is not a waiting packet (see Neighbor resolution)."
        if spec.has("backpressure"):
            created += (" A packet that is held stays `WAITING` (see Backpressure), so it counts as a waiting packet "
                        "of its in port.")
        return "\n\n".join([
            "The waiting packets of a port are the packets that are `WAITING` and whose in port it is. The ingress "
            f"limit is {p['limit']} packets. When a packet arrives on a port of the router that has {p['limit']} or "
            "more waiting packets, not counting the packet that arrived, " + self.drop_text(p) + " "
            + arrival_place(spec, self.NAME),
            created,
        ])

    def drop_reasons(self, spec, p):
        return [("INGRESS", "its in port had too many waiting packets when a packet arrived on it (see Ingress "
                            "limits)")]

    def packet_rules(self, spec, p):
        if p["drop"] == "TAIL":
            return ["A packet that arrives on a port that has many waiting packets may be dropped (see Ingress "
                    "limits)."]
        return ["A packet that arrives on a port that has many waiting packets may be dropped, or make a waiting "
                "packet of that port be dropped (see Ingress limits)."]

    def port_report_fields(self, spec, p):
        return ["`<ingress>` is the number of packets dropped with the reason `INGRESS` whose in port is the port"]

    def shape(self, gen, p, focus):
        if not focus:
            return
        hot = gen.rnd.choice(gen.ports)
        for packet in gen.packets:
            if gen.chance(0.7):
                packet.port = hot
                packet.tick = gen.rnd.choice(gen.bursts)
