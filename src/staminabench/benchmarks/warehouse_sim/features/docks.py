"""Docks (see engine/features/docks.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.features.shipping import lets_ship, order_rules

ORDERS = ("NUMBER", "PRIORITY", "LARGEST")
ORDER_SUMMARIES = {
    "NUMBER": "The shipping step now takes the orders in the order of their numbers",
    "PRIORITY": "The shipping step now takes the orders by priority",
    "LARGEST": "The shipping step now takes the orders by their picked units, the most first",
}


def docks_text(n: int) -> str:
    return "1 dock" if n == 1 else f"{n} docks"


def orders_text(n: int) -> str:
    return "1 order" if n == 1 else f"{n} orders"


def ship_verb(n: int) -> str:
    return "1 order ships" if n == 1 else f"{n} orders ship"


class DocksDef(FeatureDef):
    NAME = "docks"
    TITLE = "Docks"
    ADDED = "Orders now ship at the docks of the warehouse, which limit the orders that ship in one shipping step"
    RESTRICTS_SHIPPING = True

    def sample_params(self, spec, rnd):
        return {"docks": rnd.choice((1, 2)), "order": rnd.choice(ORDERS)}

    def param_changes(self, spec, p, rnd):
        docks = 3 - p["docks"]
        changes = [ParamChange("order", order, ORDER_SUMMARIES[order]) for order in ORDERS if order != p["order"]]
        return changes + [ParamChange("docks", docks, f"The warehouse now has {docks_text(docks)} instead of "
                                                      f"{docks_text(p['docks'])}")]

    def ship_order_text(self, spec, p):
        if p["order"] == "PRIORITY":
            return ("by priority, the orders of priority 1 first, then those of priority 2, then those of priority "
                    "3, and orders of equal priority in the order of their numbers, the smallest first")
        if p["order"] == "LARGEST":
            return ("by their picked units at the start of the step, the most first, and orders with equal picked "
                    "units in the order of their numbers, the smallest first")
        return ""

    def section(self, spec, p):
        n = p["docks"]
        taken = "1 order has" if n == 1 else f"{n} orders have"
        return (f"The warehouse has {docks_text(n)}, and each order that ships takes a dock for the rest of the "
                f"shipping step: at most {ship_verb(n)} in one shipping step. When the shipping step reaches an order "
                f"{lets_ship(spec, self.NAME)}, after {taken} already shipped in this step, the order does not ship "
                "in this step: the simulator writes `WAIT <order>`. An order that does not ship takes no dock.")

    def events(self, spec, p):
        return [Event("WAIT", "order", "The order could ship, but every dock was taken.")]

    def ship_rules(self, spec, p):
        return [f"At most {ship_verb(p['docks'])} in one shipping step (see Docks)."] + order_rules(spec, self.NAME)

    def report_lines(self, spec, p):
        n = p["docks"]
        return [f"`DOCKS <full> <waits>`, where full is the number of shipping steps in which {orders_text(n)} "
                "shipped, and waits is the number of `WAIT` events."]
