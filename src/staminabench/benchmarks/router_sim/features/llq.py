"""Low-latency queue (see engine/features/llq.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange


class LlqDef(FeatureDef):
    NAME = "llq"
    TITLE = "Low-latency queue"
    ADDED = "Packets of priority 1 are now sent before the other packets of a port, whatever the scheduling policy"

    def sample_params(self, spec, rnd):
        return {"burst": rnd.choice((2, 3)), "other": rnd.choice(("POLICY", "OLDEST"))}

    def param_changes(self, spec, p, rnd):
        burst = 5 - p["burst"]
        return [
            ParamChange("burst", burst, f"A port now sends at most {burst} packets of priority 1 in a row while it "
                                        f"has other packets, instead of {p['burst']}"),
            ParamChange("other", "OLDEST" if p["other"] == "POLICY" else "POLICY",
                        "After a run of packets of priority 1, a port now sends the other packet that is first in "
                        "queue order" if p["other"] == "POLICY" else
                        "After a run of packets of priority 1, a port now sends the other packet that is first in "
                        "the order of the scheduling policy"),
        ]

    def section(self, spec, p):
        from staminabench.benchmarks.router_sim.features import active  # the registry imports this module
        b = p["burst"]
        may = " that it may send" if any(d.RESTRICTS_PORTS for d, _ in active(spec)) else ""
        other = ("the first packet of priority 2 or 3 in the order of the scheduling policy" if p["other"] == "POLICY"
                 else "of its packets of priority 2 or 3, the one that is first in queue order, whatever the "
                      "scheduling policy")
        parts = [
            "Each port has a run: the number of packets of priority 1 that it began to send since it last began to "
            "send a packet of priority 2 or 3, or since tick 0. Every `SEND` event of the port counts: when the "
            "port begins to send a packet of priority 1, its run grows by 1, and when it begins to send a packet of "
            "priority 2 or 3, its run becomes 0. At tick 0 the run of every port is 0.",
            f"When an `IDLE` port takes a packet in the sending step (see Sending), the scheduling policy puts the "
            f"packets of its queue{may} in its order, as usual. Then, when the run of the port is less than {b}, or "
            "when these packets are all of priority 1, or all of priority 2 or 3, the port takes the first packet "
            "of priority 1 in that order, or the first packet in that order when none has priority 1. Otherwise, "
            f"when its run is {b} or more and it has packets of priority 1 and packets of priority 2 or 3, it takes "
            f"{other}. So a port sends at most {b} packets of priority 1 in a row while it has other packets to "
            "send, and then one other packet.",
        ]
        if spec.has("noise") and spec.param("noise", "retry") == "RESEND":
            parts.append("A packet that a port lost on its link and that is queued again (see Noisy links) counts "
                         "again when the port begins to send it again.")
        return "\n\n".join(parts)

    def send_rules(self, spec, p):
        return ["Packets of priority 1 come first, within a limit (see Low-latency queue)."]

    def port_report_fields(self, spec, p):
        return [f"`<yields>` is the number of times that the port began to send a packet of priority 2 or 3 while "
                f"its run was {p['burst']} or more"]

    def shape(self, gen, p, focus):
        if focus:
            for k in gen.packets:
                if gen.chance(0.35):
                    k.prio = 1
