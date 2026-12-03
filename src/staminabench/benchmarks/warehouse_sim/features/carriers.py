"""Carriers (see engine/features/carriers.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.features.shipping import lets_ship, order_rules


def pickup_text(p) -> str:
    first, period = p["first"], p["period"]
    ticks = ", ".join(str(first + k * period) for k in range(3))
    if first == 0:
        rule = f"A tick t is a pickup tick when t is a multiple of {period}."
    else:
        rule = f"A tick t is a pickup tick when t is {first} or more and t − {first} is a multiple of {period}."
    return (f"Carriers pick up the shipments of the warehouse at the pickup ticks: tick {first} and every {period} "
            f"ticks after it, that is, the ticks {ticks} and so on. {rule}")


def ready_text(p) -> str:
    if p["ready"] == "YES":
        return (" When, in addition, the order has had no `READY` event since it was placed or since it last "
                "shipped, the simulator writes `READY <order>`.")
    return " No event is written for it."


class CarriersDef(FeatureDef):
    NAME = "carriers"
    TITLE = "Carriers"
    ADDED = "Orders now ship only at the pickup ticks of the carriers"
    RESTRICTS_SHIPPING = True

    def sample_params(self, spec, rnd):
        period = rnd.randint(3, 6)
        return {"period": period, "first": rnd.randint(0, period - 1), "ready": rnd.choice(("YES", "NO")),
                "express": rnd.choice(("YES", "NO"))}

    def param_changes(self, spec, p, rnd):
        ready = "NO" if p["ready"] == "YES" else "YES"
        express = "NO" if p["express"] == "YES" else "YES"
        period = rnd.choice([v for v in range(3, 7) if v != p["period"]])
        first = rnd.choice([v for v in range(0, 6) if v != p["first"]])
        return [
            ParamChange("ready", ready, "An order that waits for a pickup now writes a READY event" if ready == "YES"
                        else "An order that waits for a pickup now writes no READY event"),
            ParamChange("express", express,
                        "Orders of priority 1 now ship at every tick, without waiting for a pickup" if express == "YES"
                        else "Orders of priority 1 now wait for a pickup like the other orders"),
            ParamChange("period", period, f"The carriers now come every {period} ticks instead of every "
                                          f"{p['period']} ticks"),
            ParamChange("first", first, f"The first pickup tick is now tick {first} instead of tick {p['first']}"),
        ]

    def section(self, spec, p):
        if p["express"] == "YES":
            nothing = ("In the shipping step of a tick that is not a pickup tick, only orders of priority 1 can ship: "
                       "they pass the check of the carriers at every tick, as if it were a pickup tick. The carriers "
                       "are checked for an order only when the rules before them let it ship (see Shipping).")
            reached = "an order of priority 2 or 3"
        else:
            nothing = ("In the shipping step of a tick that is not a pickup tick, no order ships. The carriers are "
                       "checked for an order only when the rules before them let it ship (see Shipping).")
            reached = "an order"
        return "\n\n".join([
            pickup_text(p),
            f"{nothing} When the shipping step reaches {reached} {lets_ship(spec, self.NAME)}, at a tick that is not "
            "a pickup tick, the order does not ship in this step, and the number of its missed pickups grows by 1."
            + ready_text(p),
        ])

    def events(self, spec, p):
        if p["ready"] == "YES":
            return [Event("READY", "order", "The order could ship, but the tick is not a pickup tick.")]
        return []

    def ship_rules(self, spec, p):
        who = "Orders of priority 2 and 3 ship" if p["express"] == "YES" else "Orders ship"
        return [f"{who} only at pickup ticks (see Carriers)."] + order_rules(spec, self.NAME)

    def order_report_fields(self, spec, p):
        return ["`<missed>` is the number of its missed pickups: the shipping steps in which it did not ship because "
                "the tick was not a pickup tick (see Carriers)"]
