"""Port budgets (see engine/features/budget.py)."""

from staminabench.benchmarks.router_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.router_sim.features.classes import congest

BUDGETS = (500, 600, 700, 800, 900)
WINDOWS = (4, 5, 6, 8)


def credit_and_budget(spec) -> str:
    """With Shaping and Port budgets on: in which order the credit and the budget act on the packets of an `IDLE`
    port that the rules of the other sections let it send, and whether the port is then held or stalled. Both
    sections write this sentence."""
    skip, over = spec.param("shaper", "skip"), spec.param("budget", "over")
    head = "When both the credit (see Shaping) and the budget (see Port budgets) of a port act, "
    if skip == "SKIP" and over == "SKIP":
        return head + ("a packet that is larger than the credit or does not fit the budget is not a packet that the "
                       "port may send. When the port takes no packet for that reason, it is held when one or more "
                       "of the packets that the rules of the other sections let it send fit its budget; otherwise "
                       "it is stalled when one or more of them are at most its credit; otherwise it is neither held "
                       "nor stalled.")
    if skip == "HOLD" and over == "WAIT":
        return head + ("the port takes its packet as the Sending section says, and the credit is checked first: when "
                       "the packet is larger than the credit, the port is held, and its budget is not checked, so it "
                       "is not stalled; otherwise, when the packet does not fit the budget, the port is stalled.")
    if skip == "HOLD":  # budget SKIP
        return head + ("the port passes over the packets that do not fit its budget and takes the first of the "
                       "others, and then it is held when that packet is larger than its credit. When none of its "
                       "packets that the rules of the other sections let it send fits its budget, it is stalled, and "
                       "not held.")
    return head + ("the port passes over the packets that are larger than its credit and takes the first of the "
                   "others, and then it is stalled when that packet does not fit its budget. When each of its packets "
                   "that the rules of the other sections let it send is larger than its credit, it is held, and not "
                   "stalled.")


class BudgetDef(FeatureDef):
    NAME = "budget"
    TITLE = "Port budgets"
    ADDED = "A port may now send only so many bytes in each window of ticks"
    RESTRICTS_PORTS = True

    def sample_params(self, spec, rnd):
        return {"budget": rnd.choice(BUDGETS), "window": rnd.choice(WINDOWS), "count": rnd.choice(("SEND", "SENT")),
                "over": rnd.choice(("WAIT", "SKIP"))}

    def param_changes(self, spec, p, rnd):
        budget = rnd.choice([v for v in BUDGETS if v != p["budget"]])
        window = rnd.choice([v for v in WINDOWS if v != p["window"]])
        return [
            ParamChange("count", "SENT", "The bytes of a packet now count toward the budget of its port when it is "
                                         "sent, no longer when the port begins to send it")
            if p["count"] == "SEND" else
            ParamChange("count", "SEND", "The bytes of a packet now count toward the budget of its port when the "
                                         "port begins to send it, no longer when it is sent"),
            ParamChange("over", "SKIP", "A port whose first packet does not fit its budget now sends the first packet "
                                        "that fits")
            if p["over"] == "WAIT" else
            ParamChange("over", "WAIT", "A port whose first packet does not fit its budget now sends nothing in that "
                                        "sending step"),
            ParamChange("budget", budget, f"The budget of a port is now {budget} bytes per window instead of "
                                          f"{p['budget']}"),
            ParamChange("window", window, f"The windows of the port budgets now last {window} ticks instead of "
                                          f"{p['window']}"),
        ]

    def count_text(self, spec, p) -> str:
        if p["count"] == "SEND":
            again = [text for name, text in (("preempt", "a preemption stopped it (see Preemption)"),
                                             ("noise", "it was lost on its link and queued again (see Noisy links)"))
                     if spec.has(name) and (name != "noise" or spec.param("noise", "retry") == "RESEND")]
            text = ("When a port begins to send a packet, at its `SEND` event, its used bytes grow by the size of the "
                    "packet, whatever happens to the packet after that: they get nothing back when the packet is "
                    "dropped before it is sent")
            if spec.has("noise"):
                text += " or lost on its link (see Noisy links)"
            text += "."
            if again:
                text += (" A packet that a port begins to send again, because " + " or ".join(again) + ", counts "
                         "again at each `SEND` event.")
            return text
        ends = [text for name, text in (("preempt", "a preemption stops it (see Preemption)"),
                                        ("noise", "the packet is lost on the link (see Noisy links)"))
                if spec.has(name)]
        text = ("When a port sends a packet, at its `SENT` event, its used bytes grow by the size of the packet. A "
                "packet counts only at its `SENT` event, in the window of that event, whatever the window in which the "
                "port began to send it. Nothing counts when a port begins to send a packet, and a packet that is "
                "dropped before it is sent never counts.")
        if ends:
            text += (" A sending that ends without a `SENT` event, because " + " or ".join(ends) + ", counts nothing; "
                     "when the packet is sent later, it counts once, at its `SENT` event.")
        return text

    def over_text(self, spec, p) -> str:
        if p["over"] == "WAIT":
            text = ("In the sending step, a port that is `IDLE` and that the rules of the other sections let send takes "
                    "its packet as the Sending section says: of its queued packets that the rules of the other "
                    "sections let it send, the first in the order in which it considers them. When that packet fits "
                    "the budget of the port, the port begins to send it. Otherwise the port is stalled: it begins no "
                    "packet in this step, and it does not look for another packet that would fit. The packet stays "
                    "queued.")
            if spec.has("shaper"):
                text += (" A port whose credit holds it (see Shaping) begins no packet, and it is not stalled in that "
                         "step.")
        else:
            text = ("In the sending step, a port that is `IDLE` and that the rules of the other sections let send "
                    "passes over the queued packets that do not fit its budget: of its queued packets that the rules of "
                    "the other sections let it send and that fit its budget, it takes the first in the order in which "
                    "it considers them, and begins to send it. When the rules of the other sections let it send one or "
                    "more of its queued packets, but none of them fits its budget, the port is stalled: it begins no "
                    "packet in this step. A packet that does not fit the budget of the port is not a packet that the "
                    "port may send (see Sending)"
                    + (": under `DRR`, a priority whose packets do not fit has no packet (see Deficit round robin)."
                       if spec.has("drr") else "."))
        return text + " The stalled steps of a port are the number of sending steps in which it was stalled."

    def section(self, spec, p):
        budget, window = p["budget"], p["window"]
        parts = [
            f"The ticks are cut into windows of {window} ticks from tick 0: a window holds the ticks from "
            f"{window} × w to {window} × w + {window - 1}, for w = 0, 1, 2 and so on. Each port has a budget of "
            f"{budget} bytes per window and its used bytes, which are 0 at tick 0. At the start of the transmission "
            f"step of every tick that is a multiple of {window}, before the remaining ticks of any port go down, the "
            "used bytes of every port become 0, whatever its state. " + self.count_text(spec, p) + " A packet fits "
            "the budget of a port when the used bytes of the port plus the size of the packet are at most "
            f"{budget}. A packet larger than {budget} bytes never fits, and it is never sent.",
            self.over_text(spec, p),
        ]
        if spec.has("cutthrough"):
            parts[-1] += (" A packet cuts through (see Cut-through) only when it fits the budget of its port; one that "
                          "does not fit stays queued, and the port is not stalled for it in the forwarding step.")
        if spec.has("shaper"):
            parts[-1] += " " + credit_and_budget(spec)
        return "\n\n".join(parts)

    def send_rules(self, spec, p):
        if p["over"] == "WAIT":
            return ["A port whose first packet does not fit its budget begins no packet in that step (see Port "
                    "budgets)."]
        return ["A port may send only the packets that fit its budget (see Port budgets)."]

    def step_notes(self, spec, p):
        return {"TRANSMISSION": ["First, at a tick that begins a window, the used bytes of every port become 0 (see "
                                 "Port budgets)."]}

    def port_report_fields(self, spec, p):
        return ["`<used>` is the used bytes of the port at the end (see Port budgets)",
                "`<stalled>` is its stalled steps"]

    def shape(self, gen, p, focus):
        """In focus, much traffic to one host, so that a queue holds packets that fit the budget and packets that do
        not."""
        if focus:
            congest(gen, 0.5)
