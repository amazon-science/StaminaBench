"""Deadlines (see engine/features/deadline.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.texts import rule_in_force

LATE_SUMMARIES = {
    "DROP": "Queued packets whose due tick has passed are now dropped at the start of the sending step",
    "KEEP": "Queued packets whose due tick has passed now stay queued",
}
TIE_SUMMARIES = {
    "QUEUE": "Under `EDF`, packets of equal due tick, and the packets without one, are now considered in queue order",
    "PRIORITY": "Under `EDF`, packets of equal due tick, and the packets without one, are now considered by priority",
}


class DeadlineDef(FeatureDef):
    NAME = "deadline"
    TITLE = "Deadlines"
    POLICIES = ("EDF",)
    ADDED = ("Packets can now carry a due tick, the key `due` of PACKET commands, and the new scheduling policy "
             "`EDF`, earliest due tick first, is added, and the scheduling policy is now `EDF`")

    def sample_params(self, spec, rnd):
        return {"late": rnd.choice(("DROP", "KEEP")), "tie": rnd.choice(("QUEUE", "PRIORITY"))}

    def param_changes(self, spec, p, rnd):
        late = "KEEP" if p["late"] == "DROP" else "DROP"
        tie = "PRIORITY" if p["tie"] == "QUEUE" else "QUEUE"
        return [ParamChange("late", late, LATE_SUMMARIES[late]), ParamChange("tie", tie, TIE_SUMMARIES[tie])]

    def late_text(self, spec, p) -> str:
        if p["late"] == "KEEP":
            return ("A packet is never dropped for its due tick: a queued packet whose due tick has passed stays "
                    "queued.")
        return ("First in the sending step of tick t, before any port takes a packet, every `QUEUED` packet whose "
                "due tick is smaller than t is dropped with the reason `LATE`, one packet after another in queue "
                "order, whatever the port whose queue holds it and the state of that port. A queued packet whose due "
                "tick is t or larger stays queued, and a packet that is `WAITING` or `SENDING` is never dropped for "
                "its due tick."
                + (" The due ticks are checked only at the start of the sending step: a packet whose due tick has "
                   "passed when it enters a queue in the forwarding step may still cut through (see Cut-through), and "
                   "it is then not dropped for its due tick." if spec.has("cutthrough") else ""))

    def section(self, spec, p):
        others = ("Other packets, also the replies (see Hop limits), have no due tick."
                  if spec.has("ttl") and spec.param("ttl", "reply") == "SEND" else "Other packets have no due tick.")
        return "\n\n".join([
            "A packet that a PACKET command with the key `due` creates has a due tick, the value of the key. "
            + others,
            self.late_text(spec, p),
            "With this section, the scheduling policy can also be `EDF`, which considers the packets by their due "
            "ticks, the earliest first. " + rule_in_force(spec, "policy", "EDF"),
        ])

    def policy_text(self, spec, p):
        if p["tie"] == "QUEUE":
            tie = "Packets of equal due tick, and the packets without one, are considered in queue order."
        else:
            tie = ("Packets of equal due tick, and the packets without one, are considered by priority, those of "
                   "priority 1 first, then those of priority 2, then those of priority 3, and packets of equal "
                   "priority in queue order.")
        return ("The scheduling policy is `EDF`: the earliest due tick first (see Deadlines). The packets that have "
                "a due tick are considered first, by due tick, the smallest first, then the packets that have no due "
                "tick. " + tie)

    def packet_keys(self, spec, p):
        return [("due=<tick>", "The `due` of a PACKET command is larger than its `at`.")]

    def drop_reasons(self, spec, p):
        if p["late"] == "DROP":
            return [("LATE", "its due tick had passed at the start of a sending step (see Deadlines)")]
        return []

    def step_notes(self, spec, p):
        if p["late"] == "DROP":
            return {"SENDING": ["First, queued packets whose due tick has passed are dropped (see Deadlines)."]}
        return {}

    def packet_report_fields(self, spec, p):
        return ["`<due>` is the due tick of the packet, or `-` when it has none"]

    def report_lines(self, spec, p):
        return ["`DUE <met> <missed>`, where met is the number of sent packets that have a due tick and whose finish "
                "tick is at most their due tick, and missed the number of sent packets that have a due tick and "
                "whose finish tick is larger than it (see Deadlines)."]

    def packet_tokens(self, gen, p, packet, focus):
        if gen.chance(0.75 if focus else 0.35):
            return [f"due={packet.tick + gen.rnd.randint(1, 10)}"]
        return []
