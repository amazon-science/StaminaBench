"""Weighted round robin (see engine/features/wrr.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import rule_in_force

WEIGHTS = (1, 2, 3, 4)
OTHER_SUMMARIES = {
    "NEW": "A packet whose priority is not that of the turn of its port now always begins a new turn of weighted "
           "round robin",
    "KEEP": "A packet whose priority is not that of the turn of its port now leaves the turn of weighted round robin "
            "as it is while the count of the turn is below its weight",
}


class WrrDef(FeatureDef):
    NAME = "wrr"
    TITLE = "Weighted round robin"
    POLICIES = ("WRR",)
    ADDED = ("The new scheduling policy `WRR`, weighted round robin over the priorities, is added, and the scheduling "
             "policy is now `WRR`")

    def sample_params(self, spec, rnd):
        return {"w1": rnd.choice((2, 3, 4)), "w2": rnd.choice((1, 2, 3)), "w3": rnd.choice((1, 2)),
                "other": rnd.choice(("NEW", "KEEP"))}

    def param_changes(self, spec, p, rnd):
        changes = []
        for k in (1, 2, 3):
            key = f"w{k}"
            value = rnd.choice([w for w in WEIGHTS if w != p[key]])
            changes.append(ParamChange(key, value, f"The weight of priority {k} of weighted round robin is now "
                                                   f"{value} instead of {p[key]}"))
        other = "KEEP" if p["other"] == "NEW" else "NEW"
        changes.append(ParamChange("other", other, OTHER_SUMMARIES[other]))
        return changes

    def turn_text(self, p) -> str:
        if p["other"] == "NEW":
            return ("When the packet has the priority of the turn and the count of the turn is below the weight of "
                    "that priority, the count grows by 1. Otherwise a new turn begins: the priority of the packet "
                    "becomes the priority of the turn, and the count becomes 1.")
        return ("While the count of the turn is below the weight of the priority of the turn, a packet of that "
                "priority makes the count grow by 1, and a packet of another priority leaves the turn as it is. When "
                "the count equals the weight of the priority of the turn, a new turn begins: the priority of the "
                "packet becomes the priority of the turn, and the count becomes 1.")

    def section(self, spec, p):
        return "\n\n".join([
            "Every port has a turn, which has a priority and a count. At tick 0 the turn of every port has the "
            f"priority 1 and the count 0. The weight of priority 1 is {p['w1']}, the weight of priority 2 is "
            f"{p['w2']} and the weight of priority 3 is {p['w3']}.",
            "Whatever the scheduling policy, each time a port begins to send a packet, its turn is updated by the "
            "rule below, with the priority that the packet has at that moment, also when the packet is dropped "
            "before it is sent. "
            + self.turn_text(p),
            "With this section, the scheduling policy can also be `WRR`, in which a port sends up to as many packets "
            "of the priority of its turn as the weight of that priority before the next priority comes first. "
            + rule_in_force(spec, "policy", "WRR", "The turns change as said above all the same."),
        ])

    def policy_text(self, spec, p):
        return ("The scheduling policy is `WRR`: weighted round robin over the priorities, in the order 1, 2, 3, "
                "then 1 again, by the turn of the port (see Weighted round robin). When the count of its turn is "
                "below the weight of the priority of its turn, the port considers first the packets of the priority "
                "of its turn; otherwise it considers first the packets of the priority that comes after the priority "
                "of its turn in that order. After the packets of that first priority come those of the next priority "
                "in that order, then those of the remaining priority. Packets of the same priority are considered in "
                "queue order.")

    def port_report_fields(self, spec, p):
        return ["`<wrrturn>` is the priority of the turn of the port at the end (see Weighted round robin)",
                "`<wrrcount>` is the count of the turn of the port at the end"]
