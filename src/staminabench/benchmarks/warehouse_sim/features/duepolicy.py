"""Duepolicy (see engine/features/duepolicy.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.features.largest import BY_PRIORITY


def work_text(p) -> str:
    if p["work"] == "NEED":
        return "its need at the start of the step"
    return ("the number of its units that it has not shipped, at the start of the step: its needed, allocated and "
            "picked units")


def late_text(spec) -> str:
    if spec.param("due", "late") == "KEEP":
        return ("A late order that goes on as before keeps its due tick, and these rules rank it like any other "
                "order with a due tick: its due tick is earlier than t, so that its slack is negative.")
    return ("A late order closes in the tally step of its due tick (see Due ticks), so that every order with a due "
            "tick that takes part in the allocation step of tick t has a due tick of t or later.")


def ties_text(p) -> str:
    if p["ties"] == "NUMBER":
        return "by their numbers, the smallest first"
    return f"by {BY_PRIORITY}, and orders of equal priority by their numbers, the smallest first"


class DuepolicyDef(FeatureDef):
    NAME = "duepolicy"
    TITLE = "Slack"
    REQUIRES = ("due",)
    POLICIES = ("SLACK", "CRITICAL")
    ADDED = ("The new allocation policies `SLACK` and `CRITICAL`, which rank the orders by how much time their due "
             "ticks leave them for the units that they still need, are added, and the allocation policy is now "
             "`SLACK`")

    def sample_params(self, spec, rnd):
        return {"work": rnd.choice(("NEED", "UNSHIPPED")), "ties": rnd.choice(("NUMBER", "PRIORITY"))}

    def param_changes(self, spec, p, rnd):
        work = "UNSHIPPED" if p["work"] == "NEED" else "NEED"
        ties = "PRIORITY" if p["ties"] == "NUMBER" else "NUMBER"
        return [
            ParamChange("work", work, "The work of an order now counts all its units that it has not shipped"
                        if work == "UNSHIPPED" else "The work of an order is now its need"),
            ParamChange("ties", ties, "The policies `SLACK` and `CRITICAL` now break ties by priority before the "
                                      "order numbers" if ties == "PRIORITY" else
                        "The policies `SLACK` and `CRITICAL` now break ties by the order numbers alone"),
        ]

    def section(self, spec, p):
        return "\n\n".join([
            "The rules of this section use the due ticks of the orders (see Due ticks). In the allocation step of "
            f"tick t, the work of an order is {work_text(p)}. The work of an order that takes part is 1 or more, as "
            "its need is. The slack of an order with a due tick is its due tick minus t minus its work; it can be 0 "
            "or negative. The critical ratio of an order whose due tick is after t is (due tick − t) × 10 / work, "
            "rounded down: ⌊(d − t) × 10 / w⌋ for the due tick d and the work w. An order whose due tick is t or "
            "earlier has no critical ratio, and an order without a due tick has neither a slack nor a critical "
            "ratio. " + late_text(spec),
            "With this section, the allocation policy can also be `SLACK` or `CRITICAL`, which rank the orders by "
            "their slack and their critical ratios; the Allocation section gives the policy in force.",
        ])

    def policy_summary(self, spec, p, policy):
        if policy == "SLACK":
            return "`SLACK`, the orders by their slack, the smallest first"
        return "`CRITICAL`, the orders by their critical ratios, the smallest first"

    def policy_text(self, spec, p):
        if spec.policy == "SLACK":
            return ("The allocation policy is `SLACK`: the orders with a due tick come "
                    "first, ranked by their slack at the start of the step (see Slack), the smallest first, and the "
                    "orders without a due tick come after them. Orders of equal slack, and the orders without a due "
                    f"tick among themselves, are ranked {ties_text(p)}.")
        return ("The allocation policy is `CRITICAL`, where t is the current tick: the orders are ranked in three "
                "groups, one after another. First come the orders whose due tick is t or earlier, ranked by their "
                "due ticks, the earliest first. Then come the orders whose due tick is after t, ranked by their "
                "critical ratios at the start of the step (see Slack), the smallest first. Last come the orders "
                "without a due tick. Orders of the first group with the same due tick, orders of the second group "
                "with the same critical ratio, and the orders of the last group among themselves are ranked "
                f"{ties_text(p)}.")

    def order_tokens(self, gen, p, order, focus):
        if focus and not any(t.startswith("due=") for t in order.tokens) and gen.chance(0.6):
            return [f"due={order.tick + gen.rnd.randint(1, 12)}"]
        return []
