"""Item statistics (see engine/features/itemstats.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list

LOTS = ("ALL", "ONHAND")
ORDERS = ("NAME", "SHIPPED")
LINE = "`FLOW <item> <received> <added> <allocated> <picked> <shipped> <scrapped> <lots>`"


def added_text(spec) -> str:
    lots = []
    if spec.has("cancel") and spec.param("cancel", "restock") == "NEW":
        lots.append("the lots of `RESTOCK` events (see Cancellations)")
    if spec.has("returns"):
        lots.append("the lots of `RETURN` events (see Returns)")
    if spec.has("merge") and spec.param("merge", "into") == "NEW":
        lots.append("the new lots of `MERGED` events (see Merges)")
    if spec.has("inbound"):
        lots.append("the lots of `EXPECT` events (see Inbound)")
    found = spec.has("idlework") and spec.param("idlework", "find") != "NONE"
    if lots:
        text = ("The field added is the sum of the units on hand with which the other lots of the item were created, "
                f"the lots that no RECEIVE command created: {and_list(lots)}")
        if found:
            text += (", plus the units that sweeps found in the lots of the item, 1 unit for each `FOUND` event that "
                     "names one of them (see Sweeps)")
        return text + "."
    if found:
        return ("Every lot of this warehouse is created by a RECEIVE command, and the field added is the number of "
                "units that sweeps found in the lots of the item, 1 unit for each `FOUND` event that names one of "
                "them (see Sweeps).")
    return "Every lot of this warehouse is created by a RECEIVE command, so the field added is 0."


def scrapped_text(spec) -> str:
    causes = []
    if spec.has("expiry"):
        causes.append("the units of the `EXPIRE` events of its lots (see Expiry)")
    if spec.has("quarantine"):
        causes.append("the units of the `FAILED` events of its lots (see Quarantine)")
    if spec.has("damage"):
        causes.append("the units of the `DAMAGED` events of its lots (see Damage)")
    if spec.has("recall"):
        causes.append("the units of the `RECALL` events of the item and of the `RECALLED` events of the tasks of its "
                      "lots (see Recall)" if spec.param("recall", "finished") != "KEEP" else
                      "the units of the `RECALL` events of the item (see Recall)")
    if spec.has("cancel") and spec.param("cancel", "restock") == "SCRAP":
        causes.append("the picked units that lines of the item scrapped as they gave them back after their order was "
                      "cancelled, whether at the cancellation or when a task of the line was finished later (see "
                      "Cancellations)" + (", which count for the item of the line, also when the line took them from "
                                          "the lots of a substitute (see Substitutes)" if spec.has("subs") else ""))
    if not causes:
        return "No rule of this warehouse scraps units, so the field scrapped is 0."
    return ("The field scrapped is the number of units of the item that were scrapped or lost, the sum of "
            f"{and_list(causes)}.")


def lots_text(p) -> str:
    if p["lots"] == "ALL":
        return ("The field lots is the number of lots of the item that were created in the run, also those that "
                "have no unit on hand at the end.")
    return "The field lots is the number of lots of the item that have 1 unit on hand or more at the end."


def order_text(p) -> str:
    if p["order"] == "NAME":
        return "The lines come in alphabetical order of their items."
    return ("The lines come in the order of their shipped units, the most first, and lines with as many shipped units "
            "in alphabetical order of their items.")


def meetings_text(spec) -> str:
    notes = []
    if spec.has("capacity"):
        notes.append("Units that a RECEIVE command turns away because they do not fit are not received: only the "
                     "units of its `RECEIVE` event count (see Capacity).")
    if spec.has("reorder"):
        notes.append("Units that arrive from the supplier take effect as a RECEIVE command and write a `RECEIVE` "
                     "event, so they count in received (see Reorder).")
    if spec.has("cancel"):
        notes.append("The tasks of cancelled orders that a picker finished count in picked, and the units that their "
                     "lines give back stay counted in picked (see Cancellations).")
    if spec.has("returns") and spec.param("returns", "mode") == "REPLACE":
        notes.append("Units that an `OPEN` order returns and needs again are no longer shipped units of the line, so "
                     "they count in shipped only when they have shipped again by the end (see Returns).")
    if spec.has("merge"):
        notes.append("The units that a merge moves out of the lots that it empties are not scrapped, and the "
                     "emptied lots stay lots of the item with no unit on hand"
                     + (", while the units count again in added with the new lot (see Merges)."
                        if spec.param("merge", "into") == "NEW" else
                        "; the units move into the oldest of the merged lots and do not count again in received or "
                        "added (see Merges)."))
    if spec.has("inbound"):
        notes.append("An expected lot counts in added with the units of its EXPECT command from its `EXPECT` event "
                     "on, whether it has arrived or not: its arrival changes no field (see Inbound).")
    if spec.has("dropship"):
        notes.append("Units on the way from the supplier have no task and no `ALLOC` event: they count in neither "
                     "allocated nor picked when they arrive as picked units with a `SUPPLIED` event, nor in received "
                     "or added, and they count in shipped once they ship (see Drop shipping).")
    if spec.has("subs"):
        notes.append("The fields allocated and picked count the units of a task for the item of its lot, which can "
                     "be a substitute for the item of its line, while shipped counts the units of a line for the "
                     "item of the line (see Substitutes).")
    return " ".join(notes)


class ItemstatsDef(FeatureDef):
    NAME = "itemstats"
    TITLE = "Item statistics"
    ADDED = "The report now has a line per item with the units that went through the warehouse"

    def sample_params(self, spec, rnd):
        return {"lots": rnd.choice(LOTS), "order": rnd.choice(ORDERS)}

    def param_changes(self, spec, p, rnd):
        lots = "ONHAND" if p["lots"] == "ALL" else "ALL"
        order = "SHIPPED" if p["order"] == "NAME" else "NAME"
        return [
            ParamChange("lots", lots,
                        "The lots field of the `FLOW` lines now counts only the lots with units on hand at the end, "
                        "instead of every lot of the item" if lots == "ONHAND" else
                        "The lots field of the `FLOW` lines now counts every lot of the item, instead of only the lots "
                        "with units on hand at the end"),
            ParamChange("order", order,
                        "The `FLOW` lines of the report now come by their shipped units, the most first, instead of "
                        "in alphabetical order of their items" if order == "SHIPPED" else
                        "The `FLOW` lines of the report now come in alphabetical order of their items, instead of by "
                        "their shipped units"),
        ]

    def section(self, spec, p):
        meetings = meetings_text(spec)
        return "\n\n".join([
            f"The report has a line {LINE} per item that has an ITEM line in the report, with counts over the whole "
            "run. In this line, received is the sum of the units of the `RECEIVE` events of the item, the units on "
            "hand with which RECEIVE commands created lots of the item. " + added_text(spec) + " The field "
            "allocated is the sum of the units of the `ALLOC` events of the item, whatever became of their tasks "
            "later, and picked is the sum of the units of the tasks of the lots of the item that a picker finished, "
            "the tasks with a `PICKED` event. The field shipped is the sum of the shipped units at the end of the "
            "lines of the item, over all orders, whatever their states. " + scrapped_text(spec) + " "
            + lots_text(p),
            order_text(p),
        ] + ([meetings] if meetings else []))

    def report_lines(self, spec, p):
        return [f"The item lines {LINE}, one per item, in the order that Item statistics gives (see Item "
                "statistics)."]
