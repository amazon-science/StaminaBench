"""Lot report (see engine/features/lotreport.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange

WHICH = ("ALL", "ONHAND")
ORDERS = ("NUMBER", "ITEM")
LINE = "`LOT <lot> <item> <created> <units> <onhand> <reserved> <tasks> <orders> <picked>`"


def which_text(p) -> str:
    if p["which"] == "ALL":
        return "Every lot of the run gets a line, also a lot that has no unit on hand at the end."
    return ("Only the lots that have 1 unit on hand or more at the end get a line: a lot that has no unit on hand at "
            "the end gets none, whatever happened to it before.")


def order_text(p) -> str:
    if p["order"] == "NUMBER":
        return "The lines come in the order of the lot numbers, the smallest first, whatever the items of the lots."
    return ("The lines come in alphabetical order of the items of the lots, and the lines of the lots of one item in "
            "the order of the lot numbers, the smallest first.")


def meetings_text(spec) -> str:
    notes = []
    if spec.has("cancel"):
        notes.append("A task that a cancellation dropped counts in tasks and orders but not in picked"
                     + (", and a task of a cancelled order that its picker finished counts in picked as well"
                        if spec.param("cancel", "picking") == "FINISH" else "") + " (see Cancellations).")
        if spec.param("cancel", "restock") == "NEW":
            notes.append("A lot that a `RESTOCK` event created is a lot like any other: created is the tick of that "
                         "event and units the picked units that were put back in it.")
    if spec.has("expiry"):
        notes.append("The units that an expiry scrapped are not picked units"
                     + (", and a task that an expiry dropped counts in tasks and orders but not in picked"
                        if spec.param("expiry", "waiting") == "DROP" else "") + " (see Expiry).")
    if spec.has("recall") and spec.param("recall", "finished") == "SCRAP":
        notes.append("A task whose units a recall scrapped has a `PICKED` event, so its units count in picked (see "
                     "Recall).")
    if spec.has("breaks") and spec.param("breaks", "mode") == "NOW":
        notes.append("A task that goes back to the task queue at a break stays one task, so it counts once in tasks, "
                     "however often it is begun (see Breaks).")
    return " ".join(notes)


class LotreportDef(FeatureDef):
    NAME = "lotreport"
    TITLE = "Lot report"
    ADDED = "The report now has a line per lot with its units, its tasks and its picked units"

    def sample_params(self, spec, rnd):
        return {"which": rnd.choice(WHICH), "order": rnd.choice(ORDERS)}

    def param_changes(self, spec, p, rnd):
        which = "ONHAND" if p["which"] == "ALL" else "ALL"
        order = "ITEM" if p["order"] == "NUMBER" else "NUMBER"
        return [
            ParamChange("which", which,
                        "The lot report now lists only the lots that have units on hand at the end, instead of every "
                        "lot" if which == "ONHAND" else
                        "The lot report now lists every lot, instead of only the lots that have units on hand at the "
                        "end"),
            ParamChange("order", order,
                        "The `LOT` lines of the report now come in alphabetical order of their items, then by lot "
                        "number, instead of by lot number only" if order == "ITEM" else
                        "The `LOT` lines of the report now come in the order of the lot numbers, instead of by item "
                        "first"),
        ]

    def section(self, spec, p):
        meetings = meetings_text(spec)
        return "\n\n".join([
            f"The report has a line {LINE} per lot that this section lists, with the values of the lot at the end "
            "of the run. In this line, created is the tick at which the lot was created, units is the number of its "
            "units on hand when it was created, and onhand and reserved are its units on hand and its reserved units "
            "at the end. The field tasks is the number of tasks that were created from the lot during the run, that "
            "is, the number of `ALLOC` events that name it, whatever happened to these tasks later. The field orders "
            "is the number of different orders that these tasks belong to, and picked is the sum of the units of "
            "those of these tasks that a picker finished, the tasks with a `PICKED` event.",
            which_text(p) + " " + order_text(p),
        ] + ([meetings] if meetings else []))

    def report_lines(self, spec, p):
        return [f"The lot lines {LINE}, one per lot that Lot report lists, in the order that it gives (see Lot "
                "report)."]
