"""Capacity (see engine/features/capacity.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list, units_text


def count_text(p) -> str:
    if p["count"] == "FREE":
        return ("the sum of the free units of all its lots", "Reserved units do not count: the units of waiting tasks "
                                                             "and of tasks being picked take no room.")
    return ("the sum of the units on hand of all its lots", "Reserved units count like the other units on hand.")


def mode_text(p) -> str:
    if p["mode"] == "FIT":
        return ("When `qty` is larger than the room, only the room fits: the simulator writes `OVERFLOW <item> "
                "<units>`, with `qty` minus the room, the units that do not fit, which leave the warehouse. Then, "
                "when the room is 1 or more, the lot is created as usual but with the room as its units on hand, and "
                "the simulator writes `RECEIVE <lot> <item> <units>` with these units. When the room is 0, no lot is "
                "created and no lot number is used.")
    return ("When `qty` is larger than the room, the whole receipt is refused: the simulator writes `REFUSED <item> "
            "<units>`, with `qty`, no lot is created and no lot number is used.")


def meetings_text(spec) -> str:
    kinds = []
    if spec.has("expiry"):
        kinds.append("expired lots")
    if spec.has("quarantine"):
        kinds += ["lots in quarantine", "lots that failed their quarantine"]
    text = []
    if kinds:
        text.append(f"Every lot counts, including {and_list(kinds)}.")
    others = []
    if spec.has("cancel") and spec.param("cancel", "restock") != "SCRAP":
        others.append("the units that a cancelled order puts back in stock (see Cancellations)")
    if spec.has("returns"):
        others.append("the lot of a return (see Returns)")
    if spec.has("inbound"):
        others.append("an expected lot (see Inbound)")
    if spec.has("idlework") and spec.param("idlework", "find") != "NONE":
        others.append("a unit that a sweep finds (see Sweeps)")
    if others:
        text.append("Only RECEIVE commands are limited by the room"
                    + (", and the units that arrive from the supplier, which take effect as a RECEIVE command (see "
                       "Reorder)" if spec.has("reorder") else "")
                    + f": {and_list(others)} come in with all their units, whatever the room, and these units count in "
                    "the room for the later RECEIVE commands like any other units.")
    elif spec.has("reorder"):
        text.append("Units that arrive from the supplier take effect as a RECEIVE command (see Reorder), so that "
                    "this rule holds for them too.")
    return " ".join(text)


class CapacityDef(FeatureDef):
    NAME = "capacity"
    TITLE = "Capacity"
    ADDED = ("The warehouse now has a capacity, and a RECEIVE command that does not fit in it is cut or "
             "refused")

    def sample_params(self, spec, rnd):
        return {"cap": rnd.randint(12, 30), "mode": rnd.choice(("FIT", "REFUSE")),
                "count": rnd.choice(("ONHAND", "FREE"))}

    def param_changes(self, spec, p, rnd):
        mode = "REFUSE" if p["mode"] == "FIT" else "FIT"
        count = "FREE" if p["count"] == "ONHAND" else "ONHAND"
        cap = rnd.choice([c for c in range(12, 31) if abs(c - p["cap"]) >= 3])
        return [
            ParamChange("mode", mode, "A RECEIVE command that does not fit in the warehouse is now refused as a whole"
                        if mode == "REFUSE" else
                        "A RECEIVE command that does not fit in the warehouse now keeps the units that fit"),
            ParamChange("count", count, "The room of the warehouse now counts only the free units of its lots"
                        if count == "FREE" else "The room of the warehouse now counts all the units on hand of its "
                                                "lots"),
            ParamChange("cap", cap, f"The capacity of the warehouse is now {units_text(cap)}, instead of "
                                    f"{units_text(p['cap'])}"),
        ]

    def section(self, spec, p):
        held, reserved = count_text(p)
        first = " ".join(s for s in [
            f"The capacity of the warehouse is {units_text(p['cap'])}. When a RECEIVE command takes effect, the "
            f"simulator first computes the room of the warehouse: {p['cap']} minus {held}, whatever their items, or 0 "
            "when that is less than 0.", reserved, meetings_text(spec),
            "When `qty` is at most the room, the lot is created as usual (see Stock)."] if s)
        return "\n\n".join([
            first,
            mode_text(p) + " The item of a RECEIVE command that creates no lot is still named by that command, and "
                           "it has its ITEM line in the report.",
        ])

    def events(self, spec, p):
        if p["mode"] == "FIT":
            return [Event("OVERFLOW", "item, units", "The units of the item did not fit in the warehouse and were "
                                                     "turned away.")]
        return [Event("REFUSED", "item, units", "A RECEIVE command of the units of the item did not fit in the "
                                                "warehouse and was refused.")]

    def stock_rules(self, spec, p):
        if p["mode"] == "FIT":
            return ["When the warehouse lacks room, a RECEIVE command creates a lot with fewer units than `qty`, or no "
                    "lot (see Capacity)."]
        return ["When the warehouse lacks room, a RECEIVE command creates no lot (see Capacity)."]

    def report_lines(self, spec, p):
        if p["mode"] == "FIT":
            return ["`CAPACITY <n> <units>`, where n is the number of `OVERFLOW` events and units the number of units "
                    "that they turned away."]
        return ["`CAPACITY <n> <units>`, where n is the number of `REFUSED` events and units the number of units of "
                "the refused RECEIVE commands."]
