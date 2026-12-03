"""Nearfull (see engine/features/nearfull.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.features.prorata import scarce

BY_PRIORITY = ("by priority, the orders of priority 1 first, then those of priority 2, then those of priority 3, "
               "and orders of equal priority")


def missing_text(p) -> str:
    if p["basis"] == "NEED":
        return ("The missing part of an order is ⌊need × 1000 / units⌋, the thousandths of its units that it still "
                "needs, where need is its need at the start of the step and units its units.")
    return ("The missing part of an order is ⌊(need + allocated) × 1000 / units⌋, the thousandths of its units that "
            "are not yet picked or shipped, where need and allocated are its need and its allocated units at the "
            "start of the step and units its units.")


def ties_text(p, noun) -> str:
    if p["tie"] == "PRIORITY":
        return f"Orders of {noun} are ranked {BY_PRIORITY} by their numbers, the smallest first."
    return f"Orders of {noun} are ranked by their numbers, the smallest first."


class NearfullDef(FeatureDef):
    NAME = "nearfull"
    TITLE = "Nearly complete orders"
    POLICIES = ("NEAR", "FEWEST")
    ADDED = ("The new allocation policies `NEAR`, which ranks first the orders closest to complete, and `FEWEST`, "
             "which ranks first the orders with the fewest short lines, are added, and the allocation policy is now "
             "`NEAR`")

    def sample_params(self, spec, rnd):
        return {"basis": rnd.choice(("NEED", "PICK")), "tie": rnd.choice(("NUMBER", "PRIORITY"))}

    def param_changes(self, spec, p, rnd):
        basis = "PICK" if p["basis"] == "NEED" else "NEED"
        tie = "PRIORITY" if p["tie"] == "NUMBER" else "NUMBER"
        return [
            ParamChange("basis", basis, "Under `NEAR`, the missing part of an order now counts its allocated units "
                                        "too" if basis == "PICK" else
                        "Under `NEAR`, the missing part of an order now counts only its need"),
            ParamChange("tie", tie, "Under `NEAR` and `FEWEST`, orders that tie are now ranked by priority before "
                                    "their numbers" if tie == "PRIORITY" else
                        "Under `NEAR` and `FEWEST`, orders that tie are now ranked by their numbers alone"),
        ]

    def section(self, spec, p):
        return ("With this section, the allocation policy can also be `NEAR`, which ranks first the orders closest to "
                "complete, or `FEWEST`, which ranks first the orders with the fewest short lines. The Allocation "
                "section gives the policy in force and how it breaks ties.")

    def policy_summary(self, spec, p, policy):
        if policy == "NEAR":
            return "`NEAR`, which ranks first the orders closest to complete"
        return "`FEWEST`, which ranks first the orders with the fewest short lines"

    def policy_text(self, spec, p):
        if spec.policy == "NEAR":
            return ("The allocation policy is `NEAR`: the orders are ranked by their missing parts, the smallest "
                    "first. " + missing_text(p) + " For example, an order of 8 units with a missing part of ⌊3 × "
                    "1000 / 8⌋ = 375 comes before an order of 2 units with a missing part of ⌊1 × 1000 / 2⌋ = 500. "
                    + ties_text(p, "equal missing parts"))
        text = ("The allocation policy is `FEWEST`: the orders are ranked by their numbers of short lines at the "
                "start of the step, the fewest first. A line is short when its need is 1 or more and the units that "
                "it can take at the start of the step, before any order of the step is allocated, as defined below, "
                "are fewer than its need. Orders with equal numbers of short lines are ranked by their need at the "
                "start of the step, the smallest first. " + ties_text(p, "equal numbers of short lines and equal "
                                                                         "need"))
        if spec.has("caps"):
            text += (" Whether a line is short does not depend on its cap: the need of a line is its whole need, "
                     "also when its cap keeps it from taking all of it in the step (see Caps).")
        if spec.has("noskip"):
            text += " No item is blocked at the start of the step (see No overtaking)."
        return text

    def shape(self, gen, p, focus):
        scarce(gen, focus)
