"""Fill rates (see engine/features/fillrate.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list

MEASURES = ("UNITS", "LINES", "ORDERS")
SCOPES = ("PLACED", "ENDED")
LINE = "`FILL <group> <filled> <total> <rate>`"
COUNTED = {"UNITS": "the shipped units", "LINES": "the lines shipped in full", "ORDERS": "the orders shipped in full"}
SCOPED = {"PLACED": "all the placed orders", "ENDED": "only the placed orders that have terminated at the end"}


def scope_text(spec, p) -> str:
    if p["scope"] == "PLACED":
        text = ("The orders that count are the orders that were placed, those with a `PLACED` event, whatever their "
                "state at the end, also those that have not terminated.")
    else:
        held = ", also when it is `HELD`" if spec.has("holds") else ""
        text = ("The orders that count are the orders that were placed, those with a `PLACED` event, and that have "
                "terminated at the end, whatever the state in which they terminated. An order that has not terminated "
                f"at the end does not count{held}.")
    if spec.has("credit") and spec.param("credit", "mode") == "REJECT":
        text += " A rejected order is not placed and does not count (see Credit)."
    return text


def measure_text(spec, p) -> str:
    if p["measure"] == "UNITS":
        return ("For the orders of a group, total is the sum of their units and filled is the sum of their shipped "
                "units, as their ORDER lines of the report give them at the end.")
    if p["measure"] == "ORDERS":
        return ("For the orders of a group, total is the number of these orders and filled is the number of those "
                "whose shipped units equal their units at the end, as their ORDER lines of the report give them.")
    text = ("For the orders of a group, total is the number of their lines at the end and filled is the number of "
            "those lines whose shipped units equal their units ordered at the end.")
    if spec.has("shortship"):
        text += (" A line whose units ordered are 0 at the end, such as a line whose needed units were all cut (see "
                 "Shorting), is filled, as its shipped units equal its units ordered.")
    if spec.has("amend"):
        text += " A line that an amend added counts like any other line, with its units ordered after the amends."
    if spec.has("kits"):
        text += (" The lines of an order with kit lines are the lines that Kits makes, one per item, and not the "
                 "lines of its ORDER command (see Kits).")
    return text


class FillrateDef(FeatureDef):
    NAME = "fillrate"
    TITLE = "Fill rates"
    ADDED = "The report now gives fill rates, for all the orders and per priority"

    def sample_params(self, spec, rnd):
        return {"measure": rnd.choice(MEASURES), "scope": rnd.choice(SCOPES)}

    def param_changes(self, spec, p, rnd):
        measure = rnd.choice([m for m in MEASURES if m != p["measure"]])
        scope = "ENDED" if p["scope"] == "PLACED" else "PLACED"
        return [
            ParamChange("measure", measure, f"The fill rates now count {COUNTED[measure]}, instead of "
                                            f"{COUNTED[p['measure']]}"),
            ParamChange("scope", scope, f"The orders of the fill rates are now {SCOPED[scope]}, instead of "
                                        f"{SCOPED[p['scope']]}"),
        ]

    def section(self, spec, p):
        changes = [change for name, change in (("aging", "all its promotions (see Aging)"),
                                               ("reprio", "all its `PRIO` events (see Priority changes)"))
                   if spec.has(name)]
        aging = (f" The priority of an order at the end is its priority after {and_list(changes)}." if changes
                 else "")
        return "\n\n".join([
            scope_text(spec, p) + " They form four groups: group `ALL` holds them all, and the groups `1`, `2` and "
            "`3` hold those whose priority" + (" at the end of the run" if changes else "") + " is 1, 2 and 3." + aging,
            measure_text(spec, p) + " The rate is the filled share in percent, rounded down, ⌊filled × 100 / "
            "total⌋, and it is `-` when total is 0, such as for a group that holds no order.",
            f"The report has a line per group, {LINE}, in the order `ALL`, `1`, `2`, `3`, also for a group that holds "
            "no order.",
        ])

    def report_lines(self, spec, p):
        return [f"The fill lines {LINE}, one per group of orders, in the order `ALL`, `1`, `2`, `3` (see Fill rates)."]
