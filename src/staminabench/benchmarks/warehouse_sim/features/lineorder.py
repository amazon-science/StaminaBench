"""Lineorder (see engine/features/lineorder.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange

RULES = ("SCARCE", "LARGEST", "REVERSE")


def rule_text(spec, p) -> str:
    if p["rule"] == "SCARCE":
        if spec.has("nomix"):
            offer = "when the lot that it chooses under Single lot offers it 6 units"
        elif spec.lots == "FIT":
            offer = "when the lot that fits it offers it 6 units (see Fitting lots)"
        elif spec.has("quotas") and spec.param("quotas", "mode") == "HARD":
            offer = "under the quota (see Quotas)"
        elif spec.has("subs"):
            offer = "when the lots of its item and of its substitutes offer it 6 units in all"
        else:
            offer = "when the lots of its item offer it 6 units in all"
        return ("The line rule is `SCARCE`: the lines are taken by the units that each of them can take when the "
                "allocation of the order begins, as the Allocation section defines them, the fewest first, and lines "
                "that can take the same number of units in line order. These units are not bounded by the need of "
                + ("the line, nor by what its cap leaves it (see Caps)" if spec.has("caps") else "the line")
                + f": a line that needs 2 units can take 6 units {offer}, and it comes after a line that can "
                "take 4.")
    if p["rule"] == "LARGEST":
        return ("The line rule is `LARGEST`: the lines are taken by their need when the allocation of the order "
                "begins, the largest first, and lines of equal need in line order.")
    made = []
    if spec.has("kits"):
        made.append("an order with kit lines has the line order that Kits gives")
    if spec.has("amend") and spec.param("amend", "new") == "ADD":
        made.append("a line that an amend added is last in line order (see Amendments)")
    also = (f" Line order is not always the order of the key `lines`: {' and '.join(made)}, and the rule reverses "
            "that line order." if made else "")
    return ("The line rule is `REVERSE`: the lines are taken in the reverse of line order, the last line in line "
            f"order first.{also}")


class LineorderDef(FeatureDef):
    NAME = "lineorder"
    TITLE = "Line ranking"
    ADDED = "The lines of an order are now allocated in the order of a line rule instead of line order"
    ORDERS_LINES = True

    def sample_params(self, spec, rnd):
        return {"rule": rnd.choice(RULES)}

    def param_changes(self, spec, p, rnd):
        return [ParamChange("rule", rule, f"The line rule is now `{rule}` instead of `{p['rule']}`")
                for rule in RULES if rule != p["rule"]]

    def section(self, spec, p):
        caps = (" So the lines that come first in this order are the first to use the cap of their order (see "
                "Caps)." if spec.has("caps") and spec.param("caps", "per") == "ORDER" else "")
        return "\n\n".join([
            "When an order is allocated, the simulator takes its lines whose need is 1 or more in the order of the "
            "line rule, not in line order. " + rule_text(spec, p),
            "This order holds for everything that the allocation of an order does line by line: the fill rule "
            "takes the lines in this order, so that their `ALLOC` events come in this order." + caps + " Every "
            "rule outside the allocation of an order that takes the lines of an order one by one keeps line order.",
        ])

    def alloc_rules(self, spec, p):
        return ["When an order is allocated, its lines are taken in the order of the line rule instead of line order "
                "(see Line ranking)."]
