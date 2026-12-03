"""Stock age (see engine/features/stockage.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list, quoted, ticks_text

CLOCKS = ("CREATED", "TOUCHED")
ITEMS = ("STOCKED", "ALL")
LINE = "`AGE <item> <onhand> <lots> <lot> <age> <old>`"
COVERED = {"STOCKED": "only the items with units on hand", "ALL": "every item of the ITEM lines"}


def created_text(spec) -> str:
    events = ["RECEIVE"]
    if spec.has("cancel") and spec.param("cancel", "restock") == "NEW":
        events.append("RESTOCK")
    if spec.has("returns"):
        events.append("RETURN")
    if spec.has("merge") and spec.param("merge", "into") == "NEW":
        events.append("MERGED")
    if spec.has("inbound"):
        events.append("EXPECT")
    names = and_list(quoted(events), "or")
    text = (f"The tick at which a lot was created is the tick of the first event that names it, its {names} event.")
    if spec.has("reorder"):
        text += " A lot that arrives from the supplier is created by its `RECEIVE` event (see Reorder)."
    return text


def clock_text(p) -> str:
    if p["clock"] == "CREATED":
        return ("The age of a lot is the number of ticks since it was created: the tick at which the simulation ended "
                "minus the tick at which the lot was created.")
    return ("The age of a lot is the number of ticks since it was last touched: the tick at which the simulation ended "
            "minus the tick of the last `ALLOC` event that names the lot, whatever happened later to the task of that "
            "event, or "
            "minus the tick at which the lot was created when no `ALLOC` event names it. When several `ALLOC` events "
            "name the lot, the last one is the one with the largest tick.")


def items_text(p) -> str:
    if p["items"] == "STOCKED":
        return ("The report has a line per item that has units on hand at the end, over all its lots, in alphabetical "
                f"order: {LINE}.")
    return f"The report has a line per item that has an ITEM line in the report, in alphabetical order: {LINE}."


def empty_text(p) -> str:
    if p["items"] == "STOCKED":
        return "An item without units on hand at the end has no `AGE` line."
    return "An item without units on hand at the end has the line `AGE <item> 0 0 - - 0`."


class StockageDef(FeatureDef):
    NAME = "stockage"
    TITLE = "Stock age"
    ADDED = "The report now gives the age of the stock of the items"

    def sample_params(self, spec, rnd):
        return {"old": rnd.randint(15, 30), "clock": rnd.choice(CLOCKS), "items": rnd.choice(ITEMS)}

    def param_changes(self, spec, p, rnd):
        old = rnd.choice([v for v in range(15, 31) if v != p["old"]])
        clock = "TOUCHED" if p["clock"] == "CREATED" else "CREATED"
        items = "ALL" if p["items"] == "STOCKED" else "STOCKED"
        return [
            ParamChange("old", old, f"The old units of an item are now the units on hand of its lots whose age is "
                                    f"larger than {ticks_text(old)}, instead of {ticks_text(p['old'])}"),
            ParamChange("clock", clock,
                        "The age of a lot now counts from its last `ALLOC` event, instead of from its creation"
                        if clock == "TOUCHED" else
                        "The age of a lot now counts from its creation, instead of from its last `ALLOC` event"),
            ParamChange("items", items, f"The `AGE` lines of the report now cover {COVERED[items]}, instead of "
                                        f"{COVERED[p['items']]}"),
        ]

    def section(self, spec, p):
        return "\n\n".join([
            "At the end of the run, every lot has an age, a number of ticks. " + clock_text(p) + " "
            + created_text(spec),
            items_text(p) + " In this line, onhand is the sum of the units on hand of all the lots of the item, lots "
            "is the number of its lots with units on hand, lot is the oldest of these lots, the one with the largest "
            "age, and the one with the smallest number among those with the largest age, age is the age of that lot, "
            "and old is the sum of the units on hand of those of these lots whose age is larger than "
            f"{ticks_text(p['old'])}. Every lot with units on hand at the end counts, also a lot that offers no unit "
            "to any line, and all its units on hand count, whether they are free or reserved. " + empty_text(p),
        ])

    def report_lines(self, spec, p):
        return [f"The stock age lines {LINE}, one per item, in alphabetical order (see Stock age)."]
