"""Last-in first-out (see engine/features/lifo.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.longest import crowd
from staminabench.benchmarks.router_sim.texts import rule_in_force

PRIO_SUMMARIES = {
    "ALL": "Under `LIFO`, the packets are now considered in reverse queue order whatever their priorities",
    "PRIORITY": "Under `LIFO`, the packets are now considered by priority first, and in reverse queue order within "
                "a priority",
}


class LifoDef(FeatureDef):
    NAME = "lifo"
    TITLE = "Last-in first-out"
    POLICIES = ("LIFO",)
    ADDED = ("The new scheduling policy `LIFO`, in which a port sends the last packet of its queue first, is added, "
             "the scheduling policy is now `LIFO`, and every port counts the packets that it sends ahead of packets "
             "that came before them in queue order")

    def sample_params(self, spec, rnd):
        return {"prio": rnd.choice(("ALL", "PRIORITY"))}

    def param_changes(self, spec, p, rnd):
        prio = "PRIORITY" if p["prio"] == "ALL" else "ALL"
        return [ParamChange("prio", prio, PRIO_SUMMARIES[prio])]

    def section(self, spec, p):
        return "\n\n".join([
            "Each port has an overtake count, which is 0 at tick 0. Whatever the scheduling policy, each time a port "
            "begins to send a packet, right after its `SEND` event, when the queue of the port holds a packet that "
            "comes before that packet in queue order, the overtake count of the port grows by 1. The packet that the "
            "port begins to send has left the queue at that moment, so it is not compared with itself, and the "
            "count grows by 1 at most, however many packets come before it. A port that begins to send the first "
            "packet of its queue in queue order does not overtake.",
            "With this section, the scheduling policy can also be `LIFO`, last in first out, in which a port sends "
            "the last packet of its queue in queue order first. "
            + rule_in_force(spec, "policy", "LIFO", "The overtake counts grow as said above all the same."),
        ])

    def policy_text(self, spec, p):
        if p["prio"] == "ALL":
            order = ("The packets are considered in reverse queue order, whatever their priorities: the last in queue "
                     "order first, then the one before it, and so on.")
        else:
            order = ("The packets are considered by priority, those of priority 1 first, then those of priority 2, "
                     "then those of priority 3, and packets of equal priority in reverse queue order, the last in "
                     "queue order first.")
        parts = ["The scheduling policy is `LIFO`: last in first out (see Last-in first-out).", order]
        if spec.has("preempt"):
            parts.append("A packet that a preemption stopped is queued again with its place in queue order (see "
                         "Preemption), so the packets that entered the queue after it come before it in this order.")
        return " ".join(parts)

    def port_report_fields(self, spec, p):
        return ["`<overtakes>` is the overtake count of the port at the end (see Last-in first-out)"]

    def shape(self, gen, p, focus):
        if focus:
            crowd(gen, 0.6)
