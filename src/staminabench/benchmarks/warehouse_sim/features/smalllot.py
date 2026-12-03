"""Smalllot (see engine/features/smalllot.py). It also holds the texts and the workload shape that the lot policies
of largelot and fitlot share."""

import dataclasses

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange

TIES = {"OLDEST": "the smallest first", "NEWEST": "the largest first"}


def ties_summary(policy: str, ties: str) -> str:
    return (f"Under the lot policy `{policy}`, lots with equally many units are now taken in the order of their "
            f"numbers, {TIES[ties]}")


def held_text(spec) -> str:
    """The sentence on the units that lots hold for reservations, which count among their free units."""
    if not spec.has("reserve"):
        return ""
    return " Units that a lot holds for reservations count among its free units here (see Reservations)."


def moment_text(units: str) -> str:
    """The sentences on when the lots are ranked by `units`, which change during the allocation step."""
    return (f"Whenever the lots are ranked for a line, they are ranked by their {units} at that moment, after the "
            "tasks created before in the step. When the line takes units, they are ranked once, when it begins, and "
            "the line takes from them in that order: a lot does not move while the line takes units from the lots "
            "before it.")


def more_lots(gen) -> None:
    """The shape of a workload in focus: some receipts become two lots of the same item at the same tick, of random
    sizes and sometimes of equal sizes, so that items often have several lots at once. Each new receipt gets its own
    list of tokens, since the features add their keys to it."""
    receipts = []
    for r in gen.receipts:
        if r.qty < 3 or not gen.chance(0.5):
            receipts.append(r)
            continue
        k = r.qty // 2 if gen.chance(0.3) else gen.rnd.randint(1, r.qty - 1)
        receipts += [dataclasses.replace(r, qty=k, tokens=list(r.tokens)),
                     dataclasses.replace(r, qty=r.qty - k, tokens=list(r.tokens))]
    gen.receipts = sorted(receipts, key=lambda r: r.tick)


class SmalllotDef(FeatureDef):
    NAME = "smalllot"
    TITLE = "Small lots"
    LOT_POLICIES = ("SMALL",)
    ADDED = ("The new lot policy `SMALL`, which takes the smallest lots of an item first, is added, and it is now "
             "the lot policy")

    def sample_params(self, spec, rnd):
        return {"count": rnd.choice(("FREE", "ONHAND")), "ties": rnd.choice(("OLDEST", "NEWEST"))}

    def param_changes(self, spec, p, rnd):
        if spec.lots != "SMALL":
            return []
        count = "ONHAND" if p["count"] == "FREE" else "FREE"
        ties = "NEWEST" if p["ties"] == "OLDEST" else "OLDEST"
        return [
            ParamChange("count", count, "The lot policy `SMALL` now ranks the lots by their units on hand"
                        if count == "ONHAND" else "The lot policy `SMALL` now ranks the lots by their free units"),
            ParamChange("ties", ties, ties_summary("SMALL", ties)),
        ]

    def section(self, spec, p):
        units = "free units first" if p["count"] == "FREE" else "units on hand first, reserved units included"
        return (f"With this section, the lot policy can also be `SMALL`, which takes the lots of an item with the "
                f"fewest {units}. The Allocation section gives the lot policy in force, when it ranks the lots "
                "and how it breaks ties.")

    def lot_policy_text(self, spec, p):
        if p["count"] == "FREE":
            return (f"The lot policy is `SMALL`: a line takes units from the lots of its item in the order of their "
                    f"free units, the fewest first, and from lots with equally many free units in the order of their "
                    f"numbers, {TIES[p['ties']]}. " + moment_text("free units") + held_text(spec))
        return (f"The lot policy is `SMALL`: a line takes units from the lots of its item in the order of their units "
                f"on hand, the fewest first, and from lots with equally many units on hand in the order of their "
                f"numbers, {TIES[p['ties']]}. The units on hand of a lot count its reserved units too, so that a lot "
                "can come after a lot that has more free units, and the tasks that lines create during the step do "
                "not move a lot. The lots that the line can take units from are still only those with free "
                "units.")

    def shape(self, gen, p, focus):
        if focus:
            more_lots(gen)
