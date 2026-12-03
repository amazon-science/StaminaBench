"""Fefo (see engine/features/fefo.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list, ticks_text


def never_text(spec) -> str:
    """The sentence on which lots never expire."""
    kinds = ["the lots whose RECEIVE command has no key `exp`"]
    if spec.has("cancel") and spec.param("cancel", "restock") == "NEW":
        kinds.append("the lots that cancelled orders put back in stock")
    if spec.has("reorder"):
        kinds.append("the lots that arrive from the supplier (see Reorder)")
    return f"The lots that never expire are {and_list(kinds)}."


def short_text(p) -> str:
    if p["short"] == "URGENT":
        return ("A line of an order whose priority is 3 may not take units from a short-dated lot: the lot offers it "
                "no unit. A short-dated lot offers the lines of orders of priority 1 and 2 its free units as usual.")
    return ("A short-dated lot is kept for the orders of priority 3: a line of an order whose priority is 1 or 2 may "
            "not take units from it, and the lot offers the lines of orders of priority 3 its free units as usual.")


def window_text(p) -> str:
    if p["margin"] == 1:
        return "its expiry tick is t + 1, so that it expires at the next tick"
    return (f"its expiry tick is one of the ticks t + 1 to t + {p['margin']}, so that it expires within the next "
            f"{ticks_text(p['margin'])}")


class FefoDef(FeatureDef):
    NAME = "fefo"
    TITLE = "Short-dated lots"
    REQUIRES = ("expiry",)
    LOT_POLICIES = ("FEFO",)
    ADDED = ("Lots that expire soon are now short-dated and kept for some orders, and the new lot policy `FEFO`, which "
             "takes the lots of an item by their expiry ticks, the soonest first, is now the lot policy")
    RESTRICTS_LOTS = True

    def sample_params(self, spec, rnd):
        return {"margin": rnd.choice((1, 2, 2, 3)), "short": rnd.choice(("URGENT", "LOW"))}

    def param_changes(self, spec, p, rnd):
        short = "LOW" if p["short"] == "URGENT" else "URGENT"
        margin = rnd.choice([m for m in (1, 2, 3) if m != p["margin"]])
        return [
            ParamChange("short", short, "A short-dated lot now offers units only to orders of priority 3"
                        if short == "LOW" else "A short-dated lot now offers no unit to orders of priority 3"),
            ParamChange("margin", margin, f"A lot is now short-dated when it expires within the next "
                                          f"{ticks_text(margin)}"),
        ]

    def section(self, spec, p):
        return "\n\n".join([
            f"In the allocation step of tick t, a lot is short-dated when {window_text(p)}. A lot that never expires "
            "is never short-dated, and a lot whose expiry tick is t or earlier has expired and offers no unit anyway "
            "(see Expiry).",
            short_text(p) + " This rule holds whatever the lot policy.",
            "With this section, the lot policy can also be `FEFO`, which takes the lots of an item by their expiry "
            "ticks, the soonest first; the Allocation section gives the lot policy in force.",
        ])

    def lot_policy_text(self, spec, p):
        return ("The lot policy is `FEFO`: a line takes units from the lots of its item in the order of their expiry "
                "ticks, the soonest first (see Expiry), and from the lots that never expire after all the lots that "
                "expire. Lots with the same expiry tick are taken in the order of their numbers, the smallest first, "
                "and so are the lots that never expire. " + never_text(spec))

    def lot_rules(self, spec, p):
        prio = "3" if p["short"] == "URGENT" else "1 or 2"
        return [f"A line of an order whose priority is {prio} may not take units from a short-dated lot (see "
                "Short-dated lots)."]

    def receive_tokens(self, gen, p, receipt, focus):
        if focus and not any(t.startswith("exp=") for t in receipt.tokens) and gen.chance(0.6):
            return [f"exp={receipt.tick + gen.rnd.randint(2, 10)}"]
        return []
