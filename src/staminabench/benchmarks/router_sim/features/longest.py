"""Longest queue (see engine/features/longest.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.roundrobin import may_send
from staminabench.benchmarks.router_sim.texts import rule_in_force

COUNT_SUMMARIES = {
    "BYTES": "Under `HEAVIEST`, the load of a priority is now the sum of the sizes of its packets instead of their "
             "number",
    "PACKETS": "Under `HEAVIEST`, the load of a priority is now the number of its packets instead of the sum of their "
               "sizes",
}
TIE_SUMMARIES = {
    "HIGH": "Under `HEAVIEST`, of priorities with equal loads the higher priority now comes first",
    "LOW": "Under `HEAVIEST`, of priorities with equal loads the lower priority now comes first",
}


def requeued(spec) -> str:
    """The words that say how a packet can be queued again after a port began to send it, by the features that are
    on, or "" when none can do it."""
    ways = []
    if spec.has("preempt"):
        ways.append("a port stopped sending it (see Preemption)")
    if spec.has("noise") and spec.param("noise", "retry") == "RESEND":
        ways.append("a port lost it on its link (see Noisy links)")
    return " or after ".join(ways)


def crowd(gen, share: float) -> None:
    """Most packets go to one destination that a route matches, so that one queue holds many packets."""
    routed = [k.dst for k in gen.packets if gen.matching(k.dst)]
    if not routed:
        return
    hot = gen.rnd.choice(routed)
    for k in gen.packets:
        if gen.chance(share):
            k.dst = hot


class LongestDef(FeatureDef):
    NAME = "longest"
    TITLE = "Longest queue"
    POLICIES = ("HEAVIEST",)
    ADDED = ("The new scheduling policy `HEAVIEST`, in which a port serves first the priority with the longest queue, "
             "is added, and the scheduling policy is now `HEAVIEST`")

    def sample_params(self, spec, rnd):
        return {"count": rnd.choice(("BYTES", "PACKETS")), "tie": rnd.choice(("HIGH", "LOW"))}

    def param_changes(self, spec, p, rnd):
        count = "PACKETS" if p["count"] == "BYTES" else "BYTES"
        tie = "LOW" if p["tie"] == "HIGH" else "HIGH"
        return [ParamChange("count", count, COUNT_SUMMARIES[count]), ParamChange("tie", tie, TIE_SUMMARIES[tie])]

    def section(self, spec, p):
        return ("With this section, the scheduling policy can also be `HEAVIEST`, in which a port serves first the "
                "priority of which its queue holds the most. " + rule_in_force(spec, "policy", "HEAVIEST"))

    def example(self, p) -> str:
        loads = {1: 300, 2: 100, 3: 400} if p["count"] == "BYTES" else {1: 1, 2: 1, 3: 2}
        rest = ("then the packet of priority 1, then the packet of priority 2"
                if p["count"] == "BYTES" or p["tie"] == "HIGH" else
                "then the packet of priority 2, then the packet of priority 1")
        return ("For example, when the queue of a port holds, in queue order, a packet of priority 1 and 300 bytes, "
                "two packets of priority 3 and 200 bytes each, and a packet of priority 2 and 100 bytes, the loads of "
                f"the priorities 1, 2 and 3 are {loads[1]}, {loads[2]} and {loads[3]}, and the port considers first "
                f"the two packets of priority 3, in queue order, {rest}.")

    def shaper_text(self, spec) -> str:
        if not spec.has("shaper"):
            return ""
        if spec.param("shaper", "skip") == "SKIP":
            return (" The loads count only the packets whose size is at most the credit of the port (see Shaping), "
                    "as the port may send no other packet.")
        return (" The credit of the port (see Shaping) does not change the loads: they count the packets of the "
                "priority whatever their sizes.")

    def policy_text(self, spec, p):
        may = may_send(spec)
        if p["count"] == "BYTES":
            load = (f"The load of a priority is the sum of the sizes of the packets of that priority in the queue of "
                    f"the port{may}, or 0 when there is none.")
        else:
            load = f"The load of a priority is the number of packets of that priority in the queue of the port{may}."
        if p["tie"] == "HIGH":
            tie = ("Of priorities with equal loads, the higher priority, the one with the smaller `prio`, comes "
                   "first.")
        else:
            tie = ("Of priorities with equal loads, the lower priority, the one with the larger `prio`, comes "
                   "first.")
        return " ".join([
            "The scheduling policy is `HEAVIEST`: the priority with the largest load first (see Longest queue). The "
            "loads are found each time the port takes a packet, from the packets of its queue at that moment.",
            load + self.shaper_text(spec),
            "The port considers first the packets of the priority with the largest load, then those of the priority "
            "with the next largest load, then those of the remaining priority.", tie,
            "Packets of the same priority are considered in queue order.", self.example(p),
        ])

    def shape(self, gen, p, focus):
        if focus:
            crowd(gen, 0.6)
