"""Order log (see engine/features/orderlog.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange

ORDERS = ("NUMBER", "FINISH")
TIMES = ("TICK", "SPAN")
LINE = "`LIFE <order> <placed> <firstalloc> <allocated> <firstship> <finish> <ships>`"


def times_text(p) -> str:
    if p["times"] == "TICK":
        return ("The fields placed, firstalloc, allocated, firstship and finish are written as ticks of the run: a "
                "first `ALLOC` event at tick 5 gives a firstalloc of 5.")
    return ("The field placed is written as a tick of the run, but the fields firstalloc, allocated, firstship and "
            "finish are written as the number of ticks from the tick of the order's ORDER command, its `at`, to "
            "their tick: for an order whose ORDER command is at tick 3, a first `ALLOC` event at tick 5 gives a "
            "firstalloc of 2, and a finish tick of 3 gives a finish of 0. A field of something that did not happen "
            "is `-` all the same.")


def order_text(p) -> str:
    if p["order"] == "NUMBER":
        return "The lines come in the order of the order numbers, the smallest first."
    return ("The lines come in the order of the finish ticks of their orders: first the orders that have terminated, "
            "by their finish ticks as ticks of the run, the earliest first, and orders with the same finish tick by "
            "their numbers, the smallest first; then the orders that have not terminated, by their numbers, the "
            "smallest first.")


def meetings_text(spec) -> str:
    notes = []
    if spec.has("credit") and spec.param("credit", "mode") == "REJECT":
        notes.append("A rejected order has a line too (see Credit): it has no `PLACED`, `ALLOC` or `SHIP` event, so "
                     "its placed, firstalloc, allocated and firstship are `-`, its ships is 0, and its finish tick is "
                     "the tick of its ORDER command.")
    if spec.has("due") and spec.param("due", "late") == "CLOSE":
        notes.append("The `SHIP` event that a late order writes as it closes, in the tally step (see Due ticks), "
                     "counts in firstship and in ships like any other `SHIP` event.")
    if spec.has("amend"):
        notes.append("An order that an amend leaves with every unit shipped enters the state `SHIPPED` without a "
                     "`SHIP` event (see Amendments): its finish tick is the tick of the amend, and its firstship and "
                     "ships do not change. An amend is not an allocation of the order, so it never sets allocated, "
                     "even when it leaves the order with a need of 0.")
    return " ".join(notes)


class OrderlogDef(FeatureDef):
    NAME = "orderlog"
    TITLE = "Order log"
    ADDED = "The report now has a line per order with the ticks of its life"

    def sample_params(self, spec, rnd):
        return {"order": rnd.choice(ORDERS), "times": rnd.choice(TIMES)}

    def param_changes(self, spec, p, rnd):
        order = "FINISH" if p["order"] == "NUMBER" else "NUMBER"
        times = "SPAN" if p["times"] == "TICK" else "TICK"
        return [
            ParamChange("order", order,
                        "The `LIFE` lines of the report now come in the order of the finish ticks of their orders, "
                        "instead of the order numbers" if order == "FINISH" else
                        "The `LIFE` lines of the report now come in the order of the order numbers, instead of the "
                        "finish ticks of their orders"),
            ParamChange("times", times,
                        "The `LIFE` lines now give their ticks after placed as the ticks since the order's ORDER "
                        "command, instead of ticks of the run" if times == "SPAN" else
                        "The `LIFE` lines now give all their ticks as ticks of the run, instead of the ticks since "
                        "the order's ORDER command"),
        ]

    def section(self, spec, p):
        meetings = meetings_text(spec)
        return "\n\n".join([
            f"The report has a line {LINE} per order of the run, whatever its state at the end. In this line, placed "
            "is the tick of the order's `PLACED` event, firstalloc the tick of its first `ALLOC` event, firstship "
            "the tick of its first `SHIP` event, and finish its finish tick, the tick that its ORDER line gives as "
            "its finish. How these ticks are written in the line is said below. The fields "
            "placed, firstalloc and firstship are `-` when the order has no such event, and finish is `-` when the "
            "order has not terminated. The field ships is the number of `SHIP` events of the order, 0 when it has "
            "none.",
            "The field allocated is the tick of the last allocation step that left the order with a need of 0: of "
            "the allocation steps in which the order was allocated, the last one at which the need of the order was "
            "0 right after its allocation, after its `ALLOC` events of that step. It is `-` when no allocation step "
            "left the order with a need of 0. An order that takes no part in a step is not allocated in it. Nothing "
            "else changes allocated: when the need of the order becomes 1 or more again later, allocated keeps the "
            "tick of that step until a later allocation step leaves the order with a need of 0 again.",
            times_text(p) + " " + order_text(p),
        ] + ([meetings] if meetings else []))

    def report_lines(self, spec, p):
        return [f"The order lines {LINE}, one per order, in the order that Order log gives (see Order log)."]
