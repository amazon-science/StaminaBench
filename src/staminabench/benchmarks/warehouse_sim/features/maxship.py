"""Maxship (see engine/features/maxship.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange


class MaxshipDef(FeatureDef):
    NAME = "maxship"
    TITLE = "Maximum shipments"
    ADDED = "Orders now ship at most a maximum number of units in one shipping step"

    def sample_params(self, spec, rnd):
        return {"max": rnd.randint(2, 5), "per": rnd.choice(("ORDER", "LINE"))}

    def param_changes(self, spec, p, rnd):
        per = "LINE" if p["per"] == "ORDER" else "ORDER"
        top = rnd.choice([v for v in (2, 3, 4, 5) if v != p["max"]])
        return [
            ParamChange("per", per, "The maximum of a shipment now holds for each line of an order on its own"
                        if per == "LINE" else
                        "The maximum of a shipment now holds for all the lines of an order together"),
            ParamChange("max", top, f"The maximum of a shipment is now {top} units instead of {p['max']}"),
        ]

    def section(self, spec, p):
        top = p["max"]
        if p["per"] == "LINE":
            cut = (f"A line of an order ships at most {top} units in one shipping step: when the order ships, each of "
                   f"its lines that has more than {top} picked units ships {top} of them, and each other line ships "
                   "all its picked units.")
        else:
            cut = (f"An order ships at most {top} units in one shipping step. When the order ships, its lines with "
                   "picked units ship them in line order: each line in turn ships as many of its picked units as the "
                   f"order can still ship in this step, that is, at most {top} minus the units that the lines before "
                   "it shipped in this step.")
        text = cut + (" The picked units that do not ship stay picked units of their lines, and they ship in later "
                      "shipping steps by the same rules. The `SHIP` event gives the units that the order shipped. The "
                      "maximum never keeps an order from shipping.")
        if spec.has("splitpick") and spec.param("splitpick", "ship") == "TOGETHER" and spec.ship == "PARTIAL":
            text += (" Picked units that Split tasks holds back take no part in this rule: the lines ship only their "
                     "picked units that are not held back, and the maximum keeps units from shipping, for the field "
                     "`<cut>`, only when the picked units that are not held back are more than it lets ship.")
        if spec.ship == "COMPLETE":
            text += (" Under the shipping rule `COMPLETE`, an order whose shipment the maximum cut still has need 0 "
                     "and no allocated unit, so that the shipping rule lets it ship its other picked units in the "
                     "next shipping step.")
        return text

    def ship_rules(self, spec, p):
        if p["per"] == "LINE":
            return [f"A line ships at most {p['max']} units in one shipping step (see Maximum shipments)."]
        return [f"An order ships at most {p['max']} units in one shipping step (see Maximum shipments)."]

    def order_report_fields(self, spec, p):
        return ["`<cut>` is the number of its shipments in which the maximum kept some of its picked units from "
                "shipping"]
