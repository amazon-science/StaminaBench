"""Reorder (see engine/features/reorder.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import ticks_text, units_text


def position_text(spec, p) -> str:
    free = "the sum of the free units of its lots" + (", except the expired lots (see Expiry)," if spec.has("expiry")
                                                      else "")
    need = (", minus its need, the sum of the needs of its lines in the orders in the state `OPEN`"
            if p["need"] == "COUNT" else "")
    text = f"The position of an item is {free} plus its units on order{need}."
    if p["need"] == "IGNORE":
        text += " The needs of the lines do not count."
    if spec.has("quarantine"):
        text += " The lots in quarantine count like the other lots."
    return text


def size_text(p) -> str:
    if p["size"] == "FIXED":
        return f"the warehouse orders {units_text(p['batch'])} of it"
    top = p["point"] + p["batch"]
    return (f"the warehouse orders as many units of it as bring its position to {top}, that is, {top} minus the "
            "position")


def items_text(spec) -> str:
    """Which items count as named, with the features on that change it."""
    notes = []
    if spec.has("kits"):
        notes.append("a kit line of an ORDER command names the parts of the kit and not the kit (see Kits)")
    if spec.has("counts"):
        notes.append("an item that only COUNT commands named is not one of them")
    if not notes and not spec.has("amend"):
        return ""
    return (": the items that have an ITEM line in the report, as the Report section counts them, at that moment"
            + "".join("; " + n for n in notes))


class ReorderDef(FeatureDef):
    NAME = "reorder"
    TITLE = "Reorder"
    ADDED = "Items are now ordered from a supplier when their position falls below a reorder point"

    def sample_params(self, spec, rnd):
        return {"point": rnd.randint(2, 5), "batch": rnd.randint(5, 10), "lead": rnd.randint(3, 8),
                "need": rnd.choice(("COUNT", "IGNORE")), "size": rnd.choice(("FIXED", "UPTO"))}

    def param_changes(self, spec, p, rnd):
        need = "IGNORE" if p["need"] == "COUNT" else "COUNT"
        size = "UPTO" if p["size"] == "FIXED" else "FIXED"
        point = rnd.choice([v for v in range(2, 6) if v != p["point"]])
        batch = rnd.choice([v for v in range(5, 11) if v != p["batch"]])
        lead = rnd.choice([v for v in range(3, 9) if v != p["lead"]])
        return [
            ParamChange("need", need, "The position of an item now counts the needs of its lines" if need == "COUNT"
                        else "The position of an item now ignores the needs of its lines"),
            ParamChange("size", size, "A reorder now brings the position of its item up to a level" if size == "UPTO"
                        else "A reorder now orders a fixed number of units"),
            ParamChange("point", point, f"The reorder point is now {point}, instead of {p['point']}"),
            ParamChange("batch", batch, f"The reorder batch is now {units_text(batch)}, instead of "
                                        f"{units_text(p['batch'])}"),
            ParamChange("lead", lead, f"Units ordered from the supplier now arrive {ticks_text(lead)} later, instead "
                                      f"of {ticks_text(p['lead'])}"),
        ]

    def section(self, spec, p):
        last = ("Capacity applies to an arrival as to any RECEIVE command: the units that it turns away are no "
                "longer on order all the same. " if spec.has("capacity") else "")
        return "\n\n".join([
            f"The warehouse orders units of an item from its supplier when the position of the item falls below the "
            f"reorder point, {p['point']}. At the end of every allocation step, after the last order is allocated, "
            "and also when no order took part in the step, the simulator takes the items that RECEIVE and ORDER "
            "commands have named so far, one after another in alphabetical order" + items_text(spec) + ". "
            + position_text(spec, p)
            + f" When the position of an item is less than {p['point']}, {size_text(p)}: the simulator writes "
            "`REORDER <item> <units>`, and these units are on order until they arrive. An item is ordered at most "
            "once in an allocation step.",
            f"Units ordered at tick t arrive at tick t + {p['lead']}, at the start of the commands step, before the "
            "commands of the workload; when several orders arrive at the same tick, they arrive in the order of "
            "their `REORDER` events. An arrival takes effect as a RECEIVE command `RECEIVE at=<tick> item=<item> "
            "qty=<units>` with the item and the units of its `REORDER` and no other key: its units are no longer on "
            "order, and a new lot is created as for any RECEIVE command, with its event `RECEIVE <lot> <item> <units>` "
            "(see Stock). "
            + last + "Units that would arrive at the tick of the END command or later never arrive, and they are "
            "still on order at the end.",
        ])

    def events(self, spec, p):
        return [Event("REORDER", "item, units", "The warehouse ordered the units of the item from its supplier.")]

    def stock_rules(self, spec, p):
        return ["A lot is also created when units ordered from the supplier arrive (see Reorder)."]

    def step_notes(self, spec, p):
        return {"COMMANDS": ["Before them, the units ordered from the supplier that arrive at tick t arrive (see "
                             "Reorder)."],
                "ALLOCATION": ["At the end of the step, the items whose position is below the reorder point are "
                               "ordered from the supplier (see Reorder)."]}

    def item_report_fields(self, spec, p):
        return ["`<onorder>` is the number of units of the item on order at the end"]
