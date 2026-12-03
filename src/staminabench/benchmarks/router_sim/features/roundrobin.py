"""Round robin (see engine/features/roundrobin.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import rule_in_force


def may_send(spec) -> str:
    """The words that the Sending section puts after "a packet" when rules of other sections can keep a port from
    sending some of its queued packets: the scheduling policy orders only those that it may send."""
    from staminabench.benchmarks.router_sim.features import active  # the registry imports this module
    return " that it may send" if any(d.RESTRICTS_PORTS for d, _ in active(spec)) else ""


WITHIN_SUMMARIES = {
    "FIFO": "Under `RR`, the packets of one priority are now considered in queue order",
    "SHORTEST": "Under `RR`, the packets of one priority are now considered by size, the smallest first",
}


class RoundrobinDef(FeatureDef):
    NAME = "roundrobin"
    TITLE = "Round robin"
    POLICIES = ("RR",)
    ADDED = ("The new scheduling policy `RR`, in which the priorities take turns at each port, is added, and the "
             "scheduling policy is now `RR`")

    def sample_params(self, spec, rnd):
        return {"within": rnd.choice(("FIFO", "SHORTEST"))}

    def param_changes(self, spec, p, rnd):
        within = "SHORTEST" if p["within"] == "FIFO" else "FIFO"
        return [ParamChange("within", within, WITHIN_SUMMARIES[within])]

    def section(self, spec, p):
        return "\n\n".join([
            "A port can have a last priority: the priority that the last packet that the port began to send had at "
            "the moment when the port began to send it. At tick 0 no port has one. Whatever the "
            "scheduling policy, each time a port begins to send a packet, the priority of that packet becomes the "
            "last priority of the port, and it stays so until the port begins to send another packet, also when "
            "that packet is dropped before it is sent.",
            "With this section, the scheduling policy can also be `RR`, in which the priorities take turns at each "
            "port, from the priority after its last priority. "
            + rule_in_force(spec, "policy", "RR", "The last priorities change as said above all the same."),
        ])

    def policy_text(self, spec, p):
        if p["within"] == "FIFO":
            within = "Packets of the same priority are considered in queue order."
        else:
            within = ("Packets of the same priority are considered by size, the smallest first, and packets of equal "
                      "size in queue order.")
        return ("The scheduling policy is `RR`: the priorities take turns at each port, in the order 1, 2, 3, then 1 "
                "again (see Round robin). The port considers first the packets of the priority that comes after its "
                "last priority in that order, then those of the priority after that one, then those of its last "
                "priority. A port that has no last priority considers first the packets of priority 1, then those of "
                "priority 2, then those of priority 3. For example, a port whose last priority is 3 takes a packet "
                "of priority 1 when its queue holds one, else one of priority 2, else one of priority 3. " + within)

    def port_report_fields(self, spec, p):
        return ["`<rrlast>` is the last priority of the port at the end (see Round robin), or `-` when it has none"]
