"""Packing (see engine/features/packing.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.features.shipping import lets_ship, order_rules
from staminabench.benchmarks.warehouse_sim.texts import ticks_text


def slots_text(n: int) -> str:
    return "1 order" if n == 1 else f"{n} orders"


def room_text(n: int) -> str:
    return "no order is being packed" if n == 1 else f"fewer than {n} orders are being packed"


def order_text(p) -> str:
    if p["order"] == "PRIORITY":
        return ("by priority, the orders of priority 1 first, then those of priority 2, then those of priority 3, "
                "and orders of equal priority in the order of their numbers, the smallest first")
    return "in the order of their numbers, the smallest first"


class PackingDef(FeatureDef):
    NAME = "packing"
    TITLE = "Packing"
    ADDED = "Orders must now be packed at a packing station before they ship"
    RESTRICTS_SHIPPING = True

    def sample_params(self, spec, rnd):
        return {"slots": rnd.choice((1, 2)), "ticks": rnd.randint(1, 3), "order": rnd.choice(("NUMBER", "PRIORITY"))}

    def param_changes(self, spec, p, rnd):
        order = "NUMBER" if p["order"] == "PRIORITY" else "PRIORITY"
        slots = 3 - p["slots"]
        ticks = rnd.choice([v for v in (1, 2, 3) if v != p["ticks"]])
        return [
            ParamChange("order", order, "The packing station now takes the orders that wait for packing by priority"
                        if order == "PRIORITY" else
                        "The packing station now takes the orders that wait for packing in the order of their numbers"),
            ParamChange("slots", slots, f"The packing station now packs {slots_text(slots)} at a time instead of "
                                        f"{slots_text(p['slots'])}"),
            ParamChange("ticks", ticks, f"Packing an order now takes {ticks_text(ticks)} instead of "
                                        f"{ticks_text(p['ticks'])}"),
        ]

    def section(self, spec, p):
        slots, ticks = p["slots"], p["ticks"]
        again = (" This holds also when the maximum of Maximum shipments lets it ship only some of its picked units."
                 if spec.has("maxship") else "")
        cut = (", even when the maximum of Maximum shipments left some of its picked units" if spec.has("maxship")
               else "")
        text = [
            f"An order ships only when it is packed. The packing station packs at most {slots_text(slots)} at a time, "
            f"and packing an order takes {ticks_text(ticks)}. An order is not packed when it is placed. From its "
            "`PACK` event to its `PACKED` event it is being packed, and from its `PACKED` event until it next ships "
            "it is packed. When it ships, it is no longer packed, so that it must be packed again before it ships "
            f"again.{again}",
            f"When the shipping step reaches an order {lets_ship(spec, self.NAME, 'that is not packed')}, the order "
            "does not ship in this step; when it is not being packed either, it waits for packing. After the last "
            f"order of the shipping step, the orders that wait for packing are taken {order_text(p)}, and each one in "
            f"turn starts packing when {room_text(slots)}: the simulator writes `PACK <order>`, and the order is "
            "being packed. The others start no packing in this step, and they wait for packing again in each later "
            "shipping step that reaches them under these rules. An order that ships in a "
            f"shipping step does not wait for packing in that step{cut}; it can wait for packing from the "
            "next shipping step on.",
            f"An order that starts packing at tick t finishes packing at tick t + {ticks}, at the start of the "
            "shipping step of that tick, before the shipping step reaches the first order: the simulator writes "
            "`PACKED <order>`, and the order is packed and no longer being packed, so that its place at the station "
            "is free. When several orders finish packing at the same tick, they do so in the order of their numbers. "
            "A packed order ships when the shipping step reaches it and the other rules let it ship, in that step or "
            "a later one. It ships its picked units as the other rules say, including the units that were picked "
            "while it was being packed or was packed.",
        ]
        ways = (["is cancelled"] if spec.has("cancel") else []) + (
            ["is late in the tally step and then terminates there, whether it ships its last units or closes (see "
             "Due ticks)"]
            if spec.has("due") and spec.param("due", "late") == "CLOSE" else [])
        if ways:
            text.append(f"When an order that is being packed {' or '.join(ways)}, it is no longer being packed, "
                        "without a `PACKED` event, and its place at the station is free at once.")
        if spec.has("holds"):
            text.append("An order that is put on hold while it is being packed goes on being packed (see Holds): it "
                        "finishes packing at its tick like any other order, also when it is `HELD` then, although "
                        "it does not ship while it is `HELD`.")
        return "\n\n".join(text)

    def events(self, spec, p):
        return [Event("PACK", "order", "The order began to be packed."),
                Event("PACKED", "order", "The order finished packing.")]

    def ship_rules(self, spec, p):
        return ["An order ships only when it is packed (see Packing)."] + order_rules(spec, self.NAME)

    def step_notes(self, spec, p):
        return {"SHIPPING": ["Before the first order, the orders whose packing ends at tick t finish packing, and "
                             "after the last order, orders that wait for packing start packing (see Packing)."]}

    def order_report_fields(self, spec, p):
        return ["`<packs>` is the number of `PACK` events of the order"]
