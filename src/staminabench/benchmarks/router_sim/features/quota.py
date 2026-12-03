"""Byte quotas (see engine/features/quota.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.acl import earlier_rules
from staminabench.benchmarks.router_sim.features.nat import origin_text
from staminabench.benchmarks.router_sim.texts import and_list, router_creates

QUOTAS = (600, 800, 1000, 1200, 1500)


class QuotaDef(FeatureDef):
    NAME = "quota"
    TITLE = "Byte quotas"
    ADDED = "The bytes that the packets of one source address may take through the router are now limited by a quota"

    def sample_params(self, spec, rnd):
        return {"quota": rnd.choice(QUOTAS), "count": rnd.choice(("FORWARD", "SENT")),
                "edge": rnd.choice(("HARD", "SOFT"))}

    def param_changes(self, spec, p, rnd):
        quota = rnd.choice([v for v in QUOTAS if v != p["quota"]])
        return [
            ParamChange("count", "SENT", "The bytes of a packet that is dropped after it entered a queue now no "
                                         "longer count for the quota of its source") if p["count"] == "FORWARD" else
            ParamChange("count", "FORWARD", "The bytes of a packet that is dropped after it entered a queue now "
                                            "still count for the quota of its source"),
            ParamChange("edge", "SOFT", "A packet whose source is still below its quota now passes the quota check "
                                        "even when it takes the source beyond the quota") if p["edge"] == "HARD" else
            ParamChange("edge", "HARD", "A packet that would take its source beyond its quota now fails the quota "
                                        "check"),
            ParamChange("quota", quota, f"The quota of a source address is now {quota} bytes instead of "
                                        f"{p['quota']}"),
        ]

    def bytes_text(self, spec, p) -> str:
        created = [kind for name, kind in (("mirror", "a copy"), ("multicast", "a replica"),
                                           ("fragment", "a fragment")) if spec.has(name)]
        also = (", also one that no forwarding step took, such as " + and_list(created, "or")) if created else ""
        if p["count"] == "FORWARD":
            text = ("The bytes of a source address at a moment are the sum of the sizes of the packets of that "
                    "source that entered a queue before that moment, each size as it was when the packet entered "
                    "the queue, whatever happened to the packet after that: the bytes of a packet that is dropped "
                    "after it entered a queue still count.")
        else:
            text = ("The bytes of a source address at a moment are the sum of the sizes of the packets of that "
                    "source that entered a queue before that moment and that are not `DROPPED` at that moment, each "
                    "size as it was when the packet entered the queue: the bytes of a packet that is queued, being "
                    "sent or sent count, and those of a packet that was dropped after it entered a queue no longer "
                    "count from its `DROP` event on.")
        return " ".join(s for s in [
            "Each source address has a quota of " + str(p["quota"]) + " bytes for the whole run. The packets of a "
            "source address are the packets whose source address it is. " + origin_text(spec),
            text,
            "A packet enters a queue at its `FORWARD` event, and it counts from that event on"
            + (", whether a PACKET command or the router created it" if router_creates(spec) else "")
            + f"{also}. A packet that has no `FORWARD` event, such as one that is "
            "dropped before it enters a queue, does not count.",
        ] if s)

    def check_text(self, spec, p) -> str:
        q = p["quota"]
        if p["edge"] == "HARD":
            rule = (f"When the bytes of its source plus the size of the packet are more than {q}, the packet is "
                    "dropped with the reason `QUOTA`: its route is not looked up, and no route's hits grow. "
                    "Otherwise it passes the check and goes on.")
        else:
            rule = (f"When the bytes of its source are {q} or more, the packet is dropped with the reason `QUOTA`: "
                    "its route is not looked up, and no route's hits grow. Otherwise it passes the check and goes "
                    "on, also when its size will take the bytes of its source beyond the quota once it enters a "
                    "queue.")
        text = " ".join([
            "When the forwarding step takes a packet, before its route is looked up, the router compares the bytes of "
            "its source with the quota.",
            rule,
            "The check changes no bytes: a packet that passes it counts only from its `FORWARD` event on, if it has "
            "one. Every packet that "
            "the step takes is checked in the same way, "
            + ("whether a PACKET command or the router created it, and " if router_creates(spec) else "")
            + "each time that a forwarding step takes it.",
        ])
        earlier = earlier_rules(spec, self.NAME, "a packet that {them} drops is not checked.")
        return text + (" " + earlier if earlier else "")

    def section(self, spec, p):
        return "\n\n".join([self.bytes_text(spec, p), self.check_text(spec, p)])

    def drop_reasons(self, spec, p):
        return [("QUOTA", "its source address had used its quota of bytes (see Byte quotas)")]

    def forward_rules(self, spec, p):
        return ["A packet whose source address has used its quota of bytes is dropped before its route is looked up "
                "(see Byte quotas)."]

    def report_lines(self, spec, p):
        translated = (" Its source address is the one that it had when it was created, also when its source "
                      "address was translated later (see Address translation)." if spec.has("nat") else "")
        return ["A line per source address of a packet that entered a queue or was dropped with the reason `QUOTA` "
                "during the run, in the order of the values of the addresses, the smallest first: `QUOTA <source> "
                "<bytes> <dropped>`, where bytes is the bytes of that source at the end and dropped the number of its "
                "packets dropped with the reason `QUOTA`. Another address has no such line." + translated]

    # Workloads

    def shape(self, gen, p, focus):
        """A few heavy sources, so that their bytes reach the quota."""
        if not focus and not gen.chance(0.3):
            return
        rnd = gen.rnd
        heavy = [gen.address() for _ in range(rnd.randint(1, 2))]
        for k in gen.packets:
            if gen.chance(0.45 if focus else 0.2):
                k.src = rnd.choice(heavy)
