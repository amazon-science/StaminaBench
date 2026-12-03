"""Anti-starvation (see engine/features/starve.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.longest import crowd, requeued
from staminabench.benchmarks.router_sim.features.roundrobin import may_send
from staminabench.benchmarks.router_sim.texts import and_list

LIMITS = (2, 3, 4)  # below most limits of Queue aging (4 to 8), which drops older packets first
SCOPE_SUMMARIES = {
    "ALL": "The age of a packet for anti-starvation is now its wait, counted from its creation",
    "QUEUED": "The age of a packet for anti-starvation now counts only the tally steps in which it was queued",
}
STREAK_SUMMARIES = {
    "ALWAYS": "A port that may send a starving packet now takes one also right after it began to send a starving "
              "packet",
    "ALTERNATE": "A port whose last packet was starving now takes its next packet as usual, even when it may send a "
                 "starving packet",
}
# (feature, the state of a port that changes by the packet that it begins to send, whatever the policy)
SEND_STATES = (("llq", "the run of the port (see Low-latency queue)"),
               ("roundrobin", "the last priority of the port (see Round robin)"),
               ("wrr", "the turn of the port of weighted round robin (see Weighted round robin)"),
               ("fairsrc", "the last packet of the port (see Fair sources)"),
               ("wfq", "the virtual time of the port (see Weighted fair queueing)"),
               ("hybrid", "the turn of the port of hybrid scheduling (see Hybrid scheduling)"))


class StarveDef(FeatureDef):
    NAME = "starve"
    TITLE = "Anti-starvation"
    ADDED = ("A queued packet that has waited long enough is now starving, and a port takes its starving packets "
             "before its other packets, whatever the scheduling policy")

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice(LIMITS), "scope": rnd.choice(("ALL", "QUEUED")),
                "streak": rnd.choice(("ALWAYS", "ALTERNATE"))}

    def param_changes(self, spec, p, rnd):
        limit = rnd.choice([v for v in LIMITS if v != p["limit"]])
        scope = "QUEUED" if p["scope"] == "ALL" else "ALL"
        streak = "ALTERNATE" if p["streak"] == "ALWAYS" else "ALWAYS"
        return [ParamChange("limit", limit, f"A queued packet is now starving once its age is {limit} instead of "
                                            f"{p['limit']}"),
                ParamChange("scope", scope, SCOPE_SUMMARIES[scope]),
                ParamChange("streak", streak, STREAK_SUMMARIES[streak])]

    def age_text(self, spec, p) -> str:
        if p["scope"] == "ALL":
            return ("The age of a packet is its wait: the number of tally steps in which it was `WAITING` or `QUEUED` "
                    "(see Ticks), so it counts from the creation of the packet.")
        text = ("The age of a packet is its queued ticks: the number of tally steps in which it was `QUEUED`. In the "
                "tally step, when the waits grow (see Ticks), the queued ticks of every `QUEUED` packet grow by 1. The "
                "tally steps in which the packet was `WAITING` do not count.")
        if requeued(spec):
            text += (f" A packet that is queued again after {requeued(spec)} keeps its queued ticks, which grow "
                     "again while it is queued; the tally steps in which it was `SENDING` do not count.")
        return text

    def pick_text(self, spec, p) -> str:
        may = may_send(spec)
        llq = " and whatever the rule of the section Low-latency queue" if spec.has("llq") else ""
        usual = ("by the scheduling policy and the rule of the section Low-latency queue" if spec.has("llq")
                 else "by the scheduling policy")
        text = (f"When an `IDLE` port takes a packet in the sending step (see Sending), and one or more of the packets "
                f"of its queue{may} are starving, the port takes a starving packet, whatever the scheduling "
                f"policy{llq}: of its starving packets{may}, the one with the largest age, and of equal ages the "
                f"first in queue order. When none of the packets of its queue{may} is starving, the port takes its "
                f"packet as usual, {usual}.")
        if spec.has("budget"):
            text += (" A starving packet that does not fit the budget of the port is not one that the port may send "
                     "(see Port budgets)." if spec.param("budget", "over") == "SKIP" else
                     " When the starving packet that the port takes does not fit its budget, the port is stalled and "
                     "begins no packet (see Port budgets).")
        if p["streak"] == "ALTERNATE":
            text += (" There is one exception: when the packet that the port began to send last was starving right "
                     f"before its `SEND` event, the port takes its next packet as usual, {usual}, even when some of "
                     "its packets are starving; that packet may be a starving one too. A port that has begun no "
                     "packet yet takes a starving packet first.")
        else:
            text += (" This holds every time the port takes a packet, also right after it began to send a starving "
                     "packet.")
        return text

    def meetings(self, spec, p) -> str:
        parts = []
        states = [text for name, text in SEND_STATES if spec.has(name)]
        if states:
            parts.append("A port begins to send a starving packet as it begins to send any other packet, and the "
                         "rules on what happens then hold as usual: " + and_list(states) + " change by the starving "
                         "packet.")
        if spec.has("drr"):
            parts.append("When the scheduling policy is `DRR`, the port first finds the priority to serve as the "
                         "Sending section says, also when it then takes a starving packet, and when it begins to send "
                         "a starving packet, the deficit of the priority of that packet goes down by its size, also "
                         "when the deficit then goes below 0 (see Deficit round robin).")
        if spec.has("shaper"):
            if spec.param("shaper", "skip") == "HOLD":
                parts.append("Under shaping, the packet that the port takes is then the starving packet, and when its "
                             "size is larger than the credit of the port, the port is held and begins no packet in "
                             "that step (see Shaping).")
            else:
                parts.append("Under shaping, a port may send only the packets whose size is at most its credit (see "
                             "Shaping), so a starving packet that is larger than the credit is passed over.")
        return " ".join(parts)

    def follower_text(self, spec, p) -> str:
        """A follower leaves the queue before its SEND event (see Coalescing), so the state alone would make it never
        starving there; the engine judges it by its age."""
        if not spec.has("coalesce"):
            return ""
        rules = "the starved count and the exception above" if p["streak"] == "ALTERNATE" else "the starved count"
        return (" A follower of a train (see Coalescing) leaves the queue right before its `SEND` event. For "
                f"{rules}, it was starving right before that event when its age was {p['limit']} or more as it left "
                "the queue.")

    def section(self, spec, p):
        parts = [
            self.age_text(spec, p) + f" A packet is starving when it is `QUEUED` and its age is {p['limit']} or "
            "more. Ages grow only in the tally step, so they do not change during the sending step.",
            self.pick_text(spec, p),
            "The starved count of a port is the number of times that it began to send a packet that was starving "
            "right before its `SEND` event, whatever the rule by which the port took it." + self.follower_text(spec, p),
        ]
        meetings = self.meetings(spec, p)
        if meetings:
            parts.insert(2, meetings)
        return "\n\n".join(parts)

    def send_rules(self, spec, p):
        return ["A port takes a starving packet before any other packet (see Anti-starvation)."]

    def port_report_fields(self, spec, p):
        return ["`<starved>` is the starved count of the port at the end (see Anti-starvation)"]

    def shape(self, gen, p, focus):
        if focus:
            crowd(gen, 0.6)
