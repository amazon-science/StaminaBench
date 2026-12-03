"""Shortship (see engine/features/shortship.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange


def count_text(spec, p) -> str:
    """How the short counts change in the tally step."""
    started = (" So does the count of a line whose need is its units ordered, a line that has no allocated, picked "
               "or shipped unit, so that only the lines that have taken units are shorted."
               if p["lines"] == "STARTED" else "")
    passed = "The orders in any other state, such as `HELD`" if spec.has("holds") else "The orders in any other state"
    if p["urgent"] == "KEEP":
        passed += (", and the orders in the state `OPEN` whose priority is 1 at that moment, whose lines are never "
                   "shorted,")
    elif spec.has("holds"):
        passed += ","
    return ("In the tally step, at the point that Ticks gives, the simulator takes the orders in the state `OPEN`, "
            "one after another in the order of their numbers, and the lines of each order one after another in line "
            f"order. The count of a line whose need is 0 becomes 0.{started} The count of any other line grows by 1, "
            f"and when it reaches {p['limit']}, the line is shorted, and its count becomes 0. {passed} are passed "
            "over: the counts of their lines do not change.")


class ShortshipDef(FeatureDef):
    NAME = "shortship"
    TITLE = "Shorting"
    ADDED = ("Lines that have needed units for too long are now shorted: their needed units are cut, so that their "
             "orders can ship without them")

    def sample_params(self, spec, rnd):
        return {"limit": rnd.randint(4, 8), "urgent": rnd.choice(("CUT", "KEEP")),
                "lines": rnd.choice(("ALL", "STARTED"))}

    def param_changes(self, spec, p, rnd):
        urgent = "KEEP" if p["urgent"] == "CUT" else "CUT"
        lines = "STARTED" if p["lines"] == "ALL" else "ALL"
        limit = rnd.choice([v for v in range(4, 9) if v != p["limit"] and abs(v - p["limit"]) <= 2])
        return [
            ParamChange("urgent", urgent, "The lines of orders of priority 1 are now never shorted" if urgent == "KEEP"
                        else "The lines of orders of priority 1 are now shorted like the others"),
            ParamChange("lines", lines, "Only the lines that have taken some of their units are now shorted"
                        if lines == "STARTED" else "Lines that have taken none of their units are now shorted too"),
            ParamChange("limit", limit, f"Needed units are now cut after {limit} tally steps in a row, instead of "
                                        f"{p['limit']}"),
        ]

    def section(self, spec, p):
        taken = ", while it has taken some of its units," if p["lines"] == "STARTED" else ","
        head = (f"When a line has a need of 1 or more in {p['limit']} tally steps in a row{taken} it is shorted, and "
                "its needed units are cut, so that the order can ship without them. Every line of an order has a short "
                "count, which is 0 when the line is created.")
        cut = ("When a line is shorted, its needed units are cut: its units ordered go down by its need, so that its "
               "need becomes 0, and the simulator writes `SHORTED <order> <item> <units>`, with the item of the "
               "line and the units cut. Its allocated, picked and shipped units stay as they are. The cut units are "
               "no longer units of the order: the units of the order, for every rule and for the report, are the "
               "sum of the units ordered of its lines after the cut, but the units of its `PLACED` event stay as "
               "they were.")
        end = ("After the lines of an order are shorted, before the next order is taken, the order is checked. When "
               "it has no unit left, as every unit of it was cut, it terminates in the state `CLOSED`, without an "
               "event. Otherwise, when all its units are shipped, it enters the state `SHIPPED`, without a `SHIP` "
               "event. Otherwise it stays `OPEN`, and it ships its other units by the shipping rule, from the next "
               "shipping step on.")
        meets = []
        if spec.has("amend"):
            meets.append("An AMEND command sets the units ordered of a line as they are after its cuts, and the "
                         "units that it adds are needed units, which can be cut again (see Amendments).")
        if spec.has("kits"):
            meets.append("A part line is shorted like any other line (see Kits).")
        if spec.has("due"):
            meets.append("The late orders of the tally step come before the short counts, so that an order that "
                         "closes as it is late is not `OPEN` here (see Due ticks)."
                         if spec.param("due", "late") == "CLOSE" else
                         "The late orders of the tally step come before the short counts (see Due ticks).")
        if spec.has("credit"):
            meets.append("The cut units no longer count in the owed units of the customer (see Credit).")
            if spec.param("credit", "mode") == "WAIT":
                meets.append("An order that is kept out by the credit of its customer is `OPEN`, and its counts "
                             "change as for any other order.")
        if spec.has("dropship"):
            meets.append("Units on the way are not needed units, so they are never cut (see Drop shipping).")
        text = [head, count_text(spec, p), cut, end]
        if meets:
            text.append(" ".join(meets))
        return "\n\n".join(text)

    def events(self, spec, p):
        return [Event("SHORTED", "order, item, units", "The needed units of the line of the item were cut.")]

    def states(self, spec, p):
        return [("CLOSED", "every unit of it was cut (see Shorting)")]

    def order_rules(self, spec, p):
        return ["The units ordered of a line go down when its needed units are cut (see Shorting)."]

    def step_notes(self, spec, p):
        return {"TALLY": ["Then lines are shorted (see Shorting)."]}

    def order_report_fields(self, spec, p):
        return ["`<shorted>` is the number of units cut from the lines of the order (see Shorting)"]

    def shape(self, gen, p, focus):
        """In focus, the lots are smaller, so that lines need units for long and take them bit by bit."""
        if focus:
            for r in gen.receipts:
                r.qty = (r.qty + 1) // 2
