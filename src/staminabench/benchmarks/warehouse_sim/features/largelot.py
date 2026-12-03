"""Largelot (see engine/features/largelot.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.features.smalllot import (TIES, held_text, moment_text, more_lots,
                                                                     ties_summary)


def safety_text(spec) -> str:
    if not spec.has("safety"):
        return ""
    return (" This holds for the split of the reserve of Safety stock too, which is made anew with the lots as they "
            "are each time a lot offers units to a protected line: a lot that the line has just taken units from can "
            "come after other lots in that split.")


class LargelotDef(FeatureDef):
    NAME = "largelot"
    TITLE = "Large lots"
    LOT_POLICIES = ("LARGE",)
    ADDED = ("The new lot policy `LARGE`, which takes the largest lots of an item first, is added, and it is now "
             "the lot policy")

    def sample_params(self, spec, rnd):
        return {"when": rnd.choice(("TAKE", "STEP")), "ties": rnd.choice(("OLDEST", "NEWEST"))}

    def param_changes(self, spec, p, rnd):
        if spec.lots != "LARGE":
            return []
        when = "STEP" if p["when"] == "TAKE" else "TAKE"
        ties = "NEWEST" if p["ties"] == "OLDEST" else "OLDEST"
        return [
            ParamChange("when", when, "The lot policy `LARGE` now ranks the lots by their free units at the start of "
                                      "the allocation step" if when == "STEP" else
                        "The lot policy `LARGE` now ranks the lots by their free units when a line takes units"),
            ParamChange("ties", ties, ties_summary("LARGE", ties)),
        ]

    def section(self, spec, p):
        when = ("free units first, counted each time the lots are ranked for a line" if p["when"] == "TAKE" else
                "free units at the start of the allocation step first, in an order kept for the whole step")
        return (f"With this section, the lot policy can also be `LARGE`, which takes the lots of an item with the most "
                f"{when}. The Allocation section gives the lot policy in force and how it breaks "
                "ties.")

    def lot_policy_text(self, spec, p):
        ties = TIES[p["ties"]]
        if p["when"] == "TAKE":
            return (f"The lot policy is `LARGE`: a line takes units from the lots of its item in the order of their "
                    f"free units, the most first, and from lots with equally many free units in the order of their "
                    f"numbers, {ties}. " + moment_text("free units") + safety_text(spec) + held_text(spec))
        return (f"The lot policy is `LARGE`: a line takes units from the lots of its item in the order of the free "
                f"units that they had at the start of the allocation step, before the first order of the step was "
                f"allocated, the most first, and from lots with equally many such units in the order of their "
                f"numbers, {ties}. The units that lines take during the step do not move a lot: it keeps its place "
                "for the whole step, also after lines took units from it and other lots now have more free units. "
                "The lots that a line can take units from are still only those that have free units at the moment."
                + held_text(spec))

    def shape(self, gen, p, focus):
        if focus:
            more_lots(gen)
