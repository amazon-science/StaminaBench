"""Hybrid scheduling (see engine/features/hybrid.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.longest import crowd
from staminabench.benchmarks.router_sim.texts import rule_in_force, priority_changers

TURN_SUMMARIES = {
    "STAY": "The turn of a port of hybrid scheduling now stays as it is when the port begins to send a packet of the "
            "other of the priorities 2 and 3",
    "MOVE": "The turn of a port of hybrid scheduling now also goes to the other priority when the port begins to "
            "send a packet of the other of the priorities 2 and 3",
}


class HybridDef(FeatureDef):
    NAME = "hybrid"
    TITLE = "Hybrid scheduling"
    POLICIES = ("HYBRID",)
    ADDED = ("The new scheduling policy `HYBRID`, in which the packets of priority 1 come first and the priorities 2 "
             "and 3 take turns, is added, and the scheduling policy is now `HYBRID`")

    def sample_params(self, spec, rnd):
        return {"turn": rnd.choice(("STAY", "MOVE"))}

    def param_changes(self, spec, p, rnd):
        turn = "MOVE" if p["turn"] == "STAY" else "STAY"
        return [ParamChange("turn", turn, TURN_SUMMARIES[turn])]

    def section(self, spec, p):
        if p["turn"] == "STAY":
            change = ("When the packet has the priority of the turn, the turn goes to the other of the priorities 2 "
                      "and 3. When it has the other of them, the turn stays as it is.")
        else:
            change = ("Whether the packet has the priority of the turn or the other of the priorities 2 and 3, the "
                      "turn goes to the other of them: from 2 to 3, or from 3 to 2.")
        return "\n\n".join([
            "Every port has a turn, which is the priority 2 or the priority 3. At tick 0 the turn of every port is 2. "
            "Whatever the scheduling policy, each time a port begins to send a packet of priority 2 or 3, at its "
            "`SEND` event, its turn changes by the priority of the packet"
            + (", the priority that it has at that moment" if priority_changers(spec) else "")
            + f", also when the packet is dropped before it is sent. {change} A packet of priority 1 leaves the "
            "turn as it is.",
            "With this section, the scheduling policy can also be `HYBRID`, in which a port sends its packets of "
            "priority 1 first and the priorities 2 and 3 take turns by the turn of the port. "
            + rule_in_force(spec, "policy", "HYBRID", "The turns change as said above all the same."),
        ])

    def policy_text(self, spec, p):
        return ("The scheduling policy is `HYBRID`: priority 1 first, then the priorities 2 and 3 take turns (see "
                "Hybrid scheduling). The port considers first its packets of priority 1, then its packets of the "
                "priority of its turn, then its packets of the other of the priorities 2 and 3, each in queue order. "
                "For example, a port whose turn is 3 and whose queue holds packets of priority 2 and 3 but none of "
                "priority 1 considers first its first packet of priority 3 in queue order.")

    def port_report_fields(self, spec, p):
        return ["`<hybridturn>` is the turn of the port at the end (see Hybrid scheduling)"]

    def shape(self, gen, p, focus):
        if focus:
            crowd(gen, 0.6)
