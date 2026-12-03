"""Due (see engine/features/due.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list, dropped_picker_pointer


def shipping_rules(spec) -> list:
    """The sections of the features on whose rules keep an order from shipping or limit its shipment in the shipping
    step."""
    rules = []
    for name, title in (("kits", "Kits"), ("splitpick", "Split tasks"), ("carriers", "Carriers"),
                        ("packing", "Packing"), ("docks", "Docks"), ("minship", "Minimum shipments"),
                        ("maxship", "Maximum shipments")):
        if spec.has(name) and (name not in ("kits", "splitpick") or spec.param(name, "ship") == "TOGETHER"):
            rules.append(title)
    return rules


def close_text(spec, p) -> str:
    if p["late"] == "KEEP":
        return "Nothing else happens to a late order: it goes on as before."
    held = ", and also when it is `HELD`" if spec.has("holds") else ""
    rules = shipping_rules(spec)
    if rules:
        held += (f", and whatever the rules of {and_list(rules)}: this shipment is not made in the shipping step, "
                 "and none of these rules applies to it or counts it")
    picker = "and a picker that was picking it stops at once and becomes `IDLE`"
    if spec.has("breaks") and spec.param("breaks", "mode") == "AFTER":
        picker += (", or, when the picker has a pending break, it begins its break at once: right after the task "
                   "is dropped, the simulator writes `BREAK <picker> <ticks>`, and the picker becomes `AWAY`, so "
                   "that it is `AWAY` when the away ticks grow later in this tally step")
    return ("A late order closes, right after its `LATE` event and before the next late order. First, when it has "
            f"picked units, it ships all of them, whatever the shipping rule{held}: the simulator writes `SHIP "
            "<order> <units> <rest>`, as in the shipping step. When the rest is 0, the order enters the state "
            "`SHIPPED`, and nothing else happens. Otherwise the simulator writes `CLOSED <order>`, and the order "
            "terminates in the state `CLOSED`. Then its waiting tasks and its tasks that are being picked are "
            "dropped, one after another in the order of their numbers: each one leaves the task queue or its "
            "picker, its units are no longer reserved units of its lot, so that they are free units of the lot "
            f"again, {picker}.{dropped_picker_pointer(spec)} No event is written for a dropped task, and a dropped "
            "task never comes back. A "
            "closed order never ships the units that it has not shipped.")


class DueDef(FeatureDef):
    NAME = "due"
    TITLE = "Due ticks"
    POLICIES = ("DUE",)
    ADDED = ("Orders can now have a due tick, with the key `due` of the ORDER command, and the allocation policy is "
             "now the new policy `DUE`, which ranks the orders by their due ticks")

    def sample_params(self, spec, rnd):
        return {"late": rnd.choice(("KEEP", "CLOSE"))}

    def param_changes(self, spec, p, rnd):
        new = "CLOSE" if p["late"] == "KEEP" else "KEEP"
        return [ParamChange("late", new, "A late order is now closed" if new == "CLOSE" else
                            "A late order now goes on as before")]

    def section(self, spec, p):
        grow = "the waits, the busy ticks and the held ticks grow" if spec.has("holds") else \
            "the waits and the busy ticks grow"
        return "\n\n".join([
            "An order whose ORDER command has the key `due` has that tick as its due tick; an order without the key "
            f"has no due tick and is never late. In the tally step of tick t, after {grow}, the orders whose due "
            "tick is t and that have not terminated are late, one after another in the order of their numbers: for "
            "each one, the simulator writes `LATE <order>`. An order that terminated before, at an earlier tick or "
            "in an earlier step of tick t, such as an order that shipped its last units in the shipping step of tick "
            "t, is not late. An order is late at most once.",
            close_text(spec, p),
        ])

    def policy_text(self, spec, p):
        return ("The allocation policy is `DUE`: the orders are ranked by their due ticks (see Due ticks), the "
                "earliest first, and after them the orders without a due tick. Orders with the same due tick, and "
                "the orders without a due tick, are ranked by their numbers, the smallest first.")

    def policy_summary(self, spec, p, policy):
        return "`DUE`, the orders by their due ticks, the earliest first"

    def order_keys(self, spec, p):
        return [("due=<tick>", "The key `due`, when present, is a tick larger than the `at` of the command, and it "
                               "may be at or after the `at` of the END command (see Due ticks).")]

    def events(self, spec, p):
        events = [Event("LATE", "order", "The order had not terminated at the tally step of its due tick.")]
        if p["late"] == "CLOSE":
            events.append(Event("CLOSED", "order", "The late order was closed."))
        return events

    def states(self, spec, p):
        if p["late"] == "CLOSE":
            return [("CLOSED", "it was late and closed (see Due ticks)")]
        return []

    def termination(self, spec, p):
        if p["late"] == "CLOSE":
            return ["When it terminates in the state `CLOSED`, its waiting tasks and its tasks that are being picked "
                    "are dropped as Due ticks says."]
        return []

    def step_notes(self, spec, p):
        return {"TALLY": ["Then the orders whose due tick is t and that have not terminated are late (see Due "
                          "ticks)."]}

    def order_report_fields(self, spec, p):
        closed = (", so that it is 0 for an order that closed, or shipped, when it was late"
                  if p["late"] == "CLOSE" else "")
        return ["`<late>` is 0 when the order was never late, and otherwise the number of ticks from its due tick to "
                "its finish tick, or to the tick at which the simulation ended when the order has not terminated"
                + closed]

    def order_tokens(self, gen, p, order, focus):
        if gen.chance(0.8 if focus else 0.3):
            return [f"due={order.tick + gen.rnd.randint(1, 12)}"]
        return []
