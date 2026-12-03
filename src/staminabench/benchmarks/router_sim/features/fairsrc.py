"""Fair sources (see engine/features/fairsrc.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.roundrobin import may_send
from staminabench.benchmarks.router_sim.texts import rule_in_force

KEY_SUMMARIES = {
    "SOURCE": "Under `FAIR`, the turns now go over the sources of the packets instead of their flows",
    "FLOW": "Under `FAIR`, the turns now go over the flows of the packets, pairs of source and destination, instead "
            "of their sources",
}


class FairsrcDef(FeatureDef):
    NAME = "fairsrc"
    TITLE = "Fair sources"
    POLICIES = ("FAIR",)
    ADDED = ("The new scheduling policy `FAIR`, in which the sources of the packets take turns at each port, is "
             "added, and the scheduling policy is now `FAIR`")

    def sample_params(self, spec, rnd):
        return {"key": rnd.choice(("SOURCE", "FLOW"))}

    def param_changes(self, spec, p, rnd):
        key = "FLOW" if p["key"] == "SOURCE" else "SOURCE"
        return [ParamChange("key", key, KEY_SUMMARIES[key])]

    def section(self, spec, p):
        if p["key"] == "SOURCE":
            turns = ("Under `FAIR`, the sources of the packets take turns. Sources are compared by their values: one "
                     "source comes after another when its value is larger.")
        else:
            turns = ("Under `FAIR`, the flows of the packets take turns. The flow of a packet is the pair of its "
                     "source address and its destination address. Flows are compared by the values of their source "
                     "addresses, and flows with the same source address by the values of their destination "
                     "addresses: one flow comes after another when its source address has a larger value, or when "
                     "the two flows have the same source address and its destination address has a larger value. "
                     "The last flow of a port is the flow of its last packet.")
        return "\n\n".join([
            "A port can have a last packet: the last packet that the port began to send. At tick 0 no port has "
            "one. Whatever the scheduling policy, each time a port begins to send a packet, that packet becomes "
            "the last packet of the port, also when it is dropped before it is sent. The last source of a port is "
            "the source address of its last packet.",
            "With this section, the scheduling policy can also be `FAIR`. " + turns + " "
            + rule_in_force(spec, "policy", "FAIR", "The last packets change as said above all the same."),
        ])

    def policy_text(self, spec, p):
        if p["key"] == "SOURCE":
            unit, after = "source", "the source with the smallest value larger than the value of its last source"
            smallest, largest = "the source with the smallest value", "the source with the largest value"
        else:
            unit, after = "flow", "the smallest flow that comes after its last flow"
            smallest, largest = "the smallest flow", "the largest flow"
        return (f"The scheduling policy is `FAIR`: the {unit}s of the packets take turns at each port, in their "
                f"order (see Fair sources). Of the {unit}s of the packets of its queue{may_send(spec)}, the port "
                f"serves first the {unit} that comes right after its last {unit}: {after}; when no {unit} comes "
                f"after it, or when the port has no last packet, {smallest}. The port considers first the packets "
                f"of that {unit}, then the packets of the next {unit} in their order, and so on, going on with "
                f"{smallest} after {largest}, until the packets of every {unit} are considered. Packets of the same "
                f"{unit} are considered in queue order. So the port takes a packet of its last {unit} only when no "
                f"other {unit} has a packet in its queue{may_send(spec)}.")

    def port_report_fields(self, spec, p):
        return ["`<fairsrc>` is the last source of the port at the end (see Fair sources), or `-` when it has no "
                "last packet"]
