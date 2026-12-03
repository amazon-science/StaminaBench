"""Deficit round robin (see engine/features/drr.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.roundrobin import may_send
from staminabench.benchmarks.router_sim.texts import and_list, bytes_text, rule_in_force

QUANTA = (100, 150, 200, 250, 300)
TIMES = {2: "two times", 3: "three times"}
EXAMPLE_SIZE = 260  # the size of the packet of the example of the policy text: it leaves a deficit for every quantum
WEIGHTS_SUMMARIES = {
    "EQUAL": "Under `DRR`, every priority now has the same quantum",
    "SCALED": "Under `DRR`, the quantum of priority 1 is now three times and the quantum of priority 2 two times the "
              "quantum of priority 3",
}
EMPTY_SUMMARIES = {
    "ZERO": "Under `DRR`, the deficit of a priority now becomes 0 when the queue of the port holds no packet of that "
            "priority anymore",
    "KEEP": "Under `DRR`, a deficit now keeps its value when the queue of the port holds no packet of its priority",
}


def quantum(p, prio: int) -> int:
    return p["quantum"] * (4 - prio) if p["weights"] == "SCALED" else p["quantum"]


class DrrDef(FeatureDef):
    NAME = "drr"
    TITLE = "Deficit round robin"
    POLICIES = ("DRR",)
    ADDED = ("The new scheduling policy `DRR`, deficit round robin over the priorities, is added, and the scheduling "
             "policy is now `DRR`")

    def sample_params(self, spec, rnd):
        return {"quantum": rnd.choice(QUANTA), "weights": rnd.choice(("EQUAL", "SCALED")),
                "empty": rnd.choice(("ZERO", "KEEP"))}

    def param_changes(self, spec, p, rnd):
        value = rnd.choice([q for q in QUANTA if q != p["quantum"]])
        if p["weights"] == "EQUAL":
            summary = f"Under `DRR`, the quantum of every priority is now {value} bytes instead of {p['quantum']}"
        else:
            summary = (f"Under `DRR`, the quantum of priority 3 is now {value} bytes instead of {p['quantum']}, and "
                       "the quanta of priorities 2 and 1 are two and three times as large")
        weights = "SCALED" if p["weights"] == "EQUAL" else "EQUAL"
        empty = "KEEP" if p["empty"] == "ZERO" else "ZERO"
        return [ParamChange("quantum", value, summary),
                ParamChange("weights", weights, WEIGHTS_SUMMARIES[weights]),
                ParamChange("empty", empty, EMPTY_SUMMARIES[empty])]

    def quantum_text(self, p) -> str:
        if p["weights"] == "EQUAL":
            return f"The quantum of every priority is {bytes_text(p['quantum'])}."
        return (f"The quantum of priority 1 is {bytes_text(quantum(p, 1))}, the quantum of priority 2 is "
                f"{bytes_text(quantum(p, 2))} and the quantum of priority 3 is {bytes_text(quantum(p, 3))}.")

    def section(self, spec, p):
        return "\n\n".join([
            "Every port has a current priority and, for each of the priorities 1, 2 and 3, a deficit: a number of "
            "bytes. At tick 0 the current priority of every port is 3, and its three deficits are 0. "
            + self.quantum_text(p) + " The current priorities and the deficits change only when the scheduling "
            "policy is `DRR`; under another policy they keep their values of tick 0.",
            "With this section, the scheduling policy can also be `DRR`, in which the priorities of a port take "
            "turns and each one may send as many bytes as its deficit. "
            + rule_in_force(spec, "policy", "DRR", "The current priority and the deficits of every port keep "
                            "their values of tick 0 for the whole run, and the report shows them."),
        ])

    def meeting_texts(self, spec):
        """The sentences of the policy text on the rules of other sections that act when a port looks for a packet or
        begins to send one."""
        texts = []
        if may_send(spec):
            texts.append("A port that has no packet that it may send does not look for a packet, and its current "
                         "priority and its deficits do not change then.")
        holds = [words for name, key, value, words in (
            ("shaper", "skip", "HOLD", "its credit is too small (see Shaping)"),
            ("budget", "over", "WAIT", "the packet does not fit its budget (see Port budgets)"))
            if spec.has(name) and spec.param(name, key) == value]
        if holds:
            texts.append("A port that looks for a packet changes its current priority and its deficits as said "
                         f"above also when it then begins no packet because {and_list(holds, 'or')}.")
        if spec.has("llq"):
            texts.append("Once the port considers its packets in this order, the rules of Low-latency queue may "
                         "make it take a packet of another priority than the current one (see Low-latency queue): "
                         "the current priority stays as it is, and the "
                         "deficit of the priority of the packet that the port begins to send goes down by its size "
                         "all the same, also below 0.")
        if spec.has("cutthrough"):
            texts.append("A port does not look for a packet that cuts through (see Cut-through): its current "
                         "priority does not change and no deficit grows then, but the deficit of the priority of that "
                         "packet goes down by its size, as for any packet that the port begins to send, also below "
                         "0.")
        return texts

    def policy_text(self, spec, p):
        q2 = quantum(p, 2)
        n = -(-EXAMPLE_SIZE // q2)
        left = n * q2 - EXAMPLE_SIZE
        if p["empty"] == "ZERO":
            empty = ("Then, when the queue of the port holds no other packet of that priority, that deficit becomes "
                     "0. In the same way, when a queued packet is dropped and the queue of its out port then holds no "
                     "other packet of its priority, the deficit of that priority of that port becomes 0.")
            after = f"goes down to {left}, and then becomes 0 since no other packet of priority 2 is left"
        else:
            empty = ("A deficit keeps its value when the queue of the port holds no packet of its priority, also "
                     "when queued packets are dropped.")
            after = f"goes down to {left}"
        grows = f"grows by {q2}" if n == 1 else f"grows by {q2} {TIMES[n]} in a row, to {n * q2}"
        return " ".join([
            "The scheduling policy is `DRR`: deficit round robin over the priorities, in the order 1, 2, 3, then 1 "
            "again, by the current priority and the deficits of the port (see Deficit round robin). Here a priority "
            f"has a packet when the queue of the port holds a packet of that priority{may_send(spec)}. When the port "
            "looks for a packet to take, it first finds the priority to serve: as long as the current priority has "
            "no packet, or the size of the first of its packets in queue order is larger than its deficit, the next "
            "priority after the current one in that order that has a packet becomes the current priority, and its "
            "deficit grows by its quantum. When no other priority has a packet, the next priority that has a packet "
            "is the current priority itself: it stays the current priority, and its deficit grows by its quantum. "
            "Then the port considers first the packets of the current priority, then those of the next priority in "
            "that order, then those of the remaining priority, each in queue order. When the port begins to send a "
            "packet, the deficit of the priority of the packet goes down by the size of the packet, and it gets "
            "nothing back when the packet is dropped before it is sent.",
            empty,
            *self.meeting_texts(spec),
            "For example, when the current priority of a port is 3, its deficits are 0 and its queue holds only one "
            f"packet, of priority 2 and {EXAMPLE_SIZE} bytes, priority 2 becomes current and its deficit {grows}; the port "
            f"takes the packet, and the deficit of priority 2 {after}.",
        ])

    def port_report_fields(self, spec, p):
        return ["`<drrprio>` is the current priority of the port at the end (see Deficit round robin)",
                "`<d1>` is the deficit of priority 1 of the port at the end",
                "`<d2>` is the deficit of priority 2 of the port at the end",
                "`<d3>` is the deficit of priority 3 of the port at the end"]
