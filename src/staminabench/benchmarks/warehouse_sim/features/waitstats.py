"""Wait statistics (see engine/features/waitstats.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange

WAITS = ("REPORT", "SPAN")
ORDERS = ("SHIPPED", "PLACED")
GROUPS = ("PRIO", "ALL")
LINE = "`WAITS <group> <count> <total> <mean> <largest> <order>`"


def orders_text(spec, p) -> str:
    if p["orders"] == "SHIPPED":
        return "The orders that count are the orders in the state `SHIPPED` at the end."
    text = ("The orders that count are all the orders that were placed, those with a `PLACED` event, whatever their "
            "state at the end, also those that have not terminated.")
    if spec.has("cancel"):
        text += " A cancelled order counts like any other (see Cancellations)."
    return text


def wait_text(p) -> str:
    if p["wait"] == "REPORT":
        return ("The wait of an order here is its wait as its `ORDER` line of the report gives it: the number of "
                "tally steps in which it was `OPEN` with a need of 1 or more.")
    text = ("The wait of an order here is the number of ticks from its placing to its finish: its finish tick minus "
            "the tick at which it was placed, the `at` of its ORDER command")
    if p["orders"] == "PLACED":
        text += (". For an order that has not terminated at the end, it is the tick at which the simulation ended "
                 "minus the tick at which it was placed")
    return text + "."


def group_text(p) -> str:
    if p["group"] == "PRIO":
        return ("The orders that count form four groups by their priorities at the end of the run: group `1` holds "
                "those of priority 1, group `2` those of priority 2, group `3` those of priority 3, and group `ALL` "
                "holds them all. The report has one line per group, in the order `1`, `2`, `3`, `ALL`, also for a "
                "group that holds no order.")
    return ("The orders that count form one group, `ALL`, whatever their priorities, and the report has one line for "
            "it.")


class WaitstatsDef(FeatureDef):
    NAME = "waitstats"
    TITLE = "Wait statistics"
    ADDED = "The report now has statistics of the waits of the orders"

    def sample_params(self, spec, rnd):
        return {"wait": rnd.choice(WAITS), "orders": rnd.choice(ORDERS), "group": rnd.choice(GROUPS)}

    def param_changes(self, spec, p, rnd):
        wait = "SPAN" if p["wait"] == "REPORT" else "REPORT"
        orders = "PLACED" if p["orders"] == "SHIPPED" else "SHIPPED"
        group = "ALL" if p["group"] == "PRIO" else "PRIO"
        return [
            ParamChange("wait", wait,
                        "The wait statistics now count the ticks from the placing of an order to its finish, "
                        "instead of the wait of its report line" if wait == "SPAN" else
                        "The wait statistics now count the wait of the report line of an order, instead of the "
                        "ticks from its placing to its finish"),
            ParamChange("orders", orders,
                        "The orders of the wait statistics are now all the placed orders, instead of the shipped "
                        "ones" if orders == "PLACED" else
                        "The orders of the wait statistics are now only the shipped orders, instead of all the "
                        "placed ones"),
            ParamChange("group", group,
                        "The `WAITS` lines of the report now give one line for all the orders, instead of one line "
                        "per priority and one for all" if group == "ALL" else
                        "The `WAITS` lines of the report now give one line per priority and one for all the orders, "
                        "instead of one line for all"),
        ]

    def section(self, spec, p):
        return "\n\n".join([
            " ".join([orders_text(spec, p), wait_text(p), group_text(p)]),
            f"The line of a group is {LINE}, where count is the number of orders of the group, total is the sum of "
            "their waits, mean is the total divided by the count and rounded down, ⌊total / count⌋, largest is "
            "the largest of their waits, and order is the name of the order of the group that has the largest wait, "
            "the one with the smallest number when several orders have it. A group that holds no order has the "
            "line `WAITS <group> 0 0 0 0 -`.",
        ])

    def report_lines(self, spec, p):
        return [f"The wait lines {LINE}, one per group of orders that Wait statistics gives, in its order (see Wait "
                "statistics)."]
