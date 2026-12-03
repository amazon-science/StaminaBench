"""Caps (see engine/features/caps.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list, units_text

CAPS = (2, 3, 4, 5)


def cap_text(p) -> str:
    cap = units_text(p["cap"])
    if p["per"] == "ORDER" and p["scope"] == "STEP":
        return (f"Every order has a cap of {cap} in each allocation step: its lines take at most {cap} in all in one "
                f"allocation step. When the allocation of an order begins, what it has left of its cap is {cap}.")
    if p["per"] == "ORDER":
        return (f"Every order has a cap of {cap} on its allocated units: an allocation never raises them above "
                f"{cap}. When the allocation of an order begins, what it has left of its cap is {cap} minus its "
                f"allocated units at that moment, or 0 when it has {p['cap']} or more allocated units.")
    if p["scope"] == "STEP":
        return (f"Every line of an order has a cap of {cap} in each allocation step: it takes at most {cap} in one "
                f"allocation step, whatever the other lines of its order take. What a line has left of its cap is "
                f"always {cap}.")
    return (f"Every line of an order has a cap of {cap} on its allocated units: an allocation never raises them "
            f"above {cap}, whatever the other lines of its order hold. What a line has left of its cap is {cap} "
            f"minus its allocated units when the allocation of its order begins, or 0 when it has {p['cap']} or "
            "more allocated units.")


def target_text(p) -> str:
    if p["per"] == "LINE":
        return "the smaller of its need and what it has left of its cap"
    return "the smaller of its need and what its order has left of its cap at that moment"


def fill_text(spec, p) -> str:
    shared = p["per"] == "ORDER"
    goes_down = (" What the order has left of its cap goes down by the units that each line takes." if shared
                 else "")
    if spec.fill == "PARTIAL":
        return ("The fill rule is `PARTIAL`: each of these lines in turn gets its target, "
                f"{target_text(p)}, and takes as many units as it can, up to its target; its other units stay "
                f"needed.{goes_down}")
    if spec.fill == "LINE":
        return ("The fill rule is `LINE`: each of these lines in turn gets its target, "
                f"{target_text(p)}, and takes units only when it can take its whole target. Then it takes its "
                f"target; otherwise it takes nothing in this step, and the next line is allocated.{goes_down} A "
                "line whose target is 0 takes nothing.")
    if shared:
        targets = ("first every one of these lines gets its target, one line after another: the smaller of its need "
                   "and what the order has left of its cap after the targets of the lines before it, so that the "
                   "targets add up to at most what the order had left when its allocation began.")
    else:
        targets = f"first every one of these lines gets its target, {target_text(p)}."
    return (f"The fill rule is `ORDER`: {targets} The order takes units only when every one of these lines can take "
            "its target. Then each of these lines in turn takes its target; otherwise no line of the order takes "
            "anything in this step. A line whose target is 0 takes nothing, and it does not keep the other lines "
            "from taking their targets.")


class CapsDef(FeatureDef):
    NAME = "caps"
    TITLE = "Caps"
    ADDED = "The lines of an order now take units under a cap in the allocation step"

    def sample_params(self, spec, rnd):
        return {"cap": rnd.choice(CAPS), "per": rnd.choice(("ORDER", "LINE")), "scope": rnd.choice(("STEP", "HELD"))}

    def param_changes(self, spec, p, rnd):
        cap = rnd.choice([c for c in CAPS if c != p["cap"]])
        per = "LINE" if p["per"] == "ORDER" else "ORDER"
        scope = "HELD" if p["scope"] == "STEP" else "STEP"
        return [
            ParamChange("cap", cap, f"The cap of allocation is now {units_text(cap)}, instead of "
                                    f"{units_text(p['cap'])}"),
            ParamChange("per", per, "Every line of an order now has a cap of its own" if per == "LINE" else
                        "The lines of an order now share one cap"),
            ParamChange("scope", scope, "The cap now limits allocated units instead of the units taken in one "
                                        "allocation step" if scope == "HELD" else
                        "The cap now limits the units taken in one allocation step instead of allocated units"),
        ]

    def section(self, spec, p):
        if p["scope"] == "HELD":
            counts = ("Allocated units are the units of tasks that are waiting or being picked: when a picker "
                      "finishes a task or a task is dropped, its units are no longer allocated, and they leave room "
                      "under the cap for the next allocation steps.")
        else:
            counts = ("Only the units that lines take in the allocation step count against the cap, and the cap "
                      "starts anew in every allocation step.")
        return "\n\n".join([
            cap_text(p),
            "When an order is allocated, the simulator takes its lines whose need is 1 or more in the order that "
            "the Allocation section gives, and the fill rule works on targets instead of needs. "
            + fill_text(spec, p),
            "A line takes its units lot by lot, in the order of the lot policy, as the Allocation section says, with "
            "its target in place of its need. " + counts,
        ])

    def alloc_rules(self, spec, p):
        return ["The lines of an order take at most what its cap leaves them, and the fill rule works on the "
                "targets that the cap gives (see Caps)."]

    def order_report_fields(self, spec, p):
        others = [(policy, title) for name, policy, title in (("prorata", "PRORATA", "Pro-rata"),
                                                               ("roundrobin", "ROUND", "Round robin"))
                  if spec.has(name)]
        under = ("" if not others else
                 f", or, under {and_list([f'`{policy}`' for policy, _ in others], 'or')}, smaller than what "
                 f"{and_list([title for _, title in others])} {'says' if len(others) == 1 else 'say'}")
        return ["`<capped>` is the number of allocation steps in which a line of the order got a target smaller "
                f"than its need{under} (see Caps)"]
