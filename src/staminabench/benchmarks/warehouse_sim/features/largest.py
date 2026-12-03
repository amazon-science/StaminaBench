"""Largest (see engine/features/largest.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list

BY_PRIORITY = "priority, the orders of priority 1 first, then those of priority 2, then those of priority 3"
PRIO_SUMMARIES = {
    "NONE": "Orders of equal size are now ranked by their numbers under `LARGEST` and `UNITS`, whatever their "
            "priorities",
    "TIES": "Orders of equal size are now ranked by priority, and only then by their numbers, under `LARGEST` and "
            "`UNITS`",
    "FIRST": "The policies `LARGEST` and `UNITS` now rank the orders by priority first, and by size only among "
             "orders of equal priority",
}


def ranking_text(policy: str, criteria) -> str:
    """The paragraph of a policy that ranks the orders by `criteria`, (noun, words) pairs, one after another, and
    then by their numbers."""
    (noun, words), *rest = criteria
    parts = [f"The allocation policy is `{policy}`: the orders are ranked by {words}."]
    nouns = [noun]
    for noun, words in rest:
        parts.append(f"Orders of {and_list([f'equal {n}' for n in nouns])} are ranked by {words}.")
        nouns.append(noun)
    parts.append(f"Orders of {and_list([f'equal {n}' for n in nouns])} are ranked by their numbers, the smallest "
                 "first.")
    return " ".join(parts)


class LargestDef(FeatureDef):
    NAME = "largest"
    TITLE = "Largest orders"
    POLICIES = ("LARGEST", "UNITS")
    ADDED = ("The new allocation policies `LARGEST`, which ranks the orders by their need, the largest first, and "
             "`UNITS`, which ranks them by their units, the largest first, are added, and the allocation policy is "
             "now `LARGEST`")

    def sample_params(self, spec, rnd):
        return {"prio": rnd.choice(("NONE", "TIES", "FIRST"))}

    def param_changes(self, spec, p, rnd):
        return [ParamChange("prio", mode, PRIO_SUMMARIES[mode]) for mode in PRIO_SUMMARIES if mode != p["prio"]]

    def section(self, spec, p):
        return (f"With this section, the allocation policy can also be {self.policy_summary(spec, p, 'LARGEST')}, "
                f"or {self.policy_summary(spec, p, 'UNITS')}. The Allocation section gives the policy in force and "
                "how it breaks ties.")

    def policy_summary(self, spec, p, policy):
        if policy == "LARGEST":
            return "`LARGEST`, which ranks the orders by their need, the largest first"
        return "`UNITS`, which ranks the orders by their units, the largest first"

    def policy_text(self, spec, p):
        need = ("need", "their need at the start of the step, the largest first")
        size = [need] if spec.policy == "LARGEST" else [("units", "their units, the largest first"), need]
        prio = [("priority", BY_PRIORITY)]
        criteria = {"NONE": size, "TIES": size + prio, "FIRST": prio + size}[p["prio"]]
        text = ranking_text(spec.policy, criteria)
        if spec.policy == "UNITS":
            text += (" The units of an order are the sum of the units ordered of all its lines, whether these units "
                     "are needed, allocated, picked or shipped.")
        if spec.has("caps"):
            text += (" The need of an order is its whole need, also when its caps keep it from taking all of it in "
                     "the step (see Caps).")
        return text
