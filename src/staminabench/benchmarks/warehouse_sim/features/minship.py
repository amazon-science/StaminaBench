"""Minship (see engine/features/minship.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.features.shipping import lets_ship, order_rules


def rest_text(p) -> str:
    if p["rest"] == "NEED":
        return "when its need is 0, even when it still has allocated units"
    return ("when all its units that it has not shipped are picked, that is, when its need is 0 and it has no "
            "allocated unit")


class MinshipDef(FeatureDef):
    NAME = "minship"
    TITLE = "Minimum shipments"
    ADDED = "Orders now ship only when they have enough picked units, or no more units to wait for"
    RESTRICTS_SHIPPING = True

    def sample_params(self, spec, rnd):
        return {"min": rnd.randint(2, 4), "rest": rnd.choice(("ALL", "NEED"))}

    def param_changes(self, spec, p, rnd):
        rest = "ALL" if p["rest"] == "NEED" else "NEED"
        low = rnd.choice([v for v in (2, 3, 4) if v != p["min"]])
        return [
            ParamChange("rest", rest, "An order with fewer picked units than the minimum now ships them once its "
                                      "need is 0" if rest == "NEED" else
                                      "An order with fewer picked units than the minimum now ships them only once "
                                      "all its units that it has not shipped are picked"),
            ParamChange("min", low, f"The minimum of a shipment is now {low} units instead of {p['min']}"),
        ]

    def section(self, spec, p):
        text = (f"When the shipping step reaches an order {lets_ship(spec, self.NAME)}, the order ships only "
                f"when it has at least {p['min']} picked units, or {rest_text(p)}. Otherwise the minimum keeps it "
                "from shipping in this step, and the step is a short step of the order.")
        held = (spec.has("splitpick") and spec.param("splitpick", "ship") == "TOGETHER" and spec.ship == "PARTIAL")
        if held or spec.has("maxship"):
            also = ([", also those that Split tasks holds back"] if held else []) + (
                [", even when the maximum of Maximum shipments lets it ship only some of them in this step"]
                if spec.has("maxship") else [])
            text += " The minimum counts all the picked units of the order" + "".join(also) + "."
        if spec.ship == "COMPLETE":
            text += (" The shipping rule is `COMPLETE`, so an order that the shipping rule lets ship has picked all "
                     "its units that it has not shipped, and the minimum never keeps it from shipping.")
        return text

    def ship_rules(self, spec, p):
        if spec.ship == "COMPLETE":
            pointer = f"Orders are checked against a minimum of {p['min']} picked units (see Minimum shipments)."
        else:
            pointer = (f"An order with fewer than {p['min']} picked units can be kept from shipping (see Minimum "
                       "shipments).")
        return [pointer] + order_rules(spec, self.NAME)

    def order_report_fields(self, spec, p):
        return ["`<short>` is the number of its short steps: the shipping steps in which the minimum kept it from "
                "shipping (see Minimum shipments)"]
