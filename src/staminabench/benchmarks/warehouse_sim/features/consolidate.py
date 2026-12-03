"""Consolidate (see engine/features/consolidate.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.features.customers import credit_waits, customer_token
from staminabench.benchmarks.warehouse_sim.texts import and_list


def ready_text(spec) -> str:
    if spec.ship == "COMPLETE":
        return ("The shipping rule is `COMPLETE`, so an order is ready when its need is 0, it has no allocated unit "
                "and it has picked units.")
    return "The shipping rule is `PARTIAL`, so an order is ready when it has picked units."


def group_text(spec, p) -> str:
    outside = ["the orders that belong to no customer"]
    if credit_waits(spec):
        outside.append("the orders that are kept out by the credit of their customer (see Credit)")
    if p["urgent"] == "ALONE":
        outside.append("the orders whose priority is 1 at the start of the shipping step")
    if p["group"] == "WINDOW":
        w = p["window"]
        head = (f"The ticks are cut into windows of {w} ticks: window 0 holds the ticks 0 to {w - 1}, window 1 the "
                f"ticks {w} to {2 * w - 1}, and so on, so that the window of tick t is ⌊t / {w}⌋. The window of an "
                "order is the window of the tick at which it was placed. The group of an order is made of the "
                "orders in the state `OPEN` of its customer whose window is its window, itself included.")
    else:
        head = ("The group of an order is made of the orders in the state `OPEN` of its customer, itself "
                "included.")
    return (f"{head} An order in any other state is in no group, and so are {and_list(outside)}: such an order "
            "ships as the other rules say, and it keeps no order from shipping.")


def kept_text(spec) -> str:
    """The rules of other sections that can keep an order of a group whose orders are all ready from shipping."""
    kept = []
    if spec.has("kits") and spec.param("kits", "ship") == "TOGETHER":
        kept.append("an order whose kit parts are not all picked (see Kits)")
    if spec.has("splitpick") and spec.param("splitpick", "ship") != "APART":
        kept.append("an order whose picked units all belong to takes whose pieces are not all picked (see Split "
                    "tasks)")
    if spec.has("minship"):
        kept.append("an order that would ship fewer units than the minimum (see Minimum shipments)")
    if spec.has("packing"):
        kept.append("an order that is not packed (see Packing)")
    if spec.has("carriers"):
        kept.append("an order at a tick that is not a pickup tick (see Carriers)")
    if spec.has("docks"):
        kept.append("an order that finds every dock taken (see Docks)")
    return f", such as {and_list(kept, 'or')}" if kept else ""


class ConsolidateDef(FeatureDef):
    NAME = "consolidate"
    TITLE = "Consolidation"
    REQUIRES = ("credit",)
    ADDED = "The orders of a customer now ship together"
    RESTRICTS_SHIPPING = True

    def sample_params(self, spec, rnd):
        return {"group": rnd.choice(("CUSTOMER", "WINDOW")), "window": rnd.randint(3, 6),
                "urgent": rnd.choice(("WAIT", "ALONE"))}

    def param_changes(self, spec, p, rnd):
        group = "WINDOW" if p["group"] == "CUSTOMER" else "CUSTOMER"
        urgent = "ALONE" if p["urgent"] == "WAIT" else "WAIT"
        changes = [
            ParamChange("group", group, "Only the orders of a customer placed in the same window of ticks now ship "
                                        "together" if group == "WINDOW" else
                                        "All the open orders of a customer now ship together"),
            ParamChange("urgent", urgent, "An order of priority 1 now ships without the other orders of its "
                                          "customer" if urgent == "ALONE" else
                                          "An order of priority 1 now ships together with the other orders of its "
                                          "customer"),
        ]
        if p["group"] == "WINDOW":
            window = rnd.choice([v for v in range(3, 7) if v != p["window"]])
            changes.append(ParamChange("window", window, f"The windows in which orders ship together are now "
                                                         f"{window} ticks long, instead of {p['window']}"))
        return changes

    def section(self, spec, p):
        text = [
            "The orders of a customer, the orders that belong to it by the key `cust` (see Credit), ship together "
            "with the other orders of their group. " + group_text(spec, p),
            "At the start of every shipping step, before the shipping step takes the first order, the simulator "
            "finds the orders that are ready: an order is ready when the shipping rule lets it ship at that moment. "
            + ready_text(spec) + " Only the shipping rule decides whether an order is ready: the rules of other "
            "sections that keep orders from shipping do not change it. When the shipping step reaches an order of a "
            "group that the shipping rule lets ship, the order ships only when every order of its group is ready; "
            "otherwise its group keeps it from shipping in this step, and the shipping step goes on with the next "
            "order, so that no other rule of the shipping step applies to the order in this step. No event is "
            "written for it. An order whose group holds no other order ships as usual.",
            "Which orders are ready is decided once, at the start of the step, for the whole step: an order of a "
            "group that ships in the step stays ready for the orders of its group after it, so that every order of "
            "a group whose orders are all ready can ship in the same step. Each of them goes through the other "
            "rules of the shipping step as usual, in the order in which the shipping step takes the orders, and "
            "these rules can still keep some of them from shipping in this step" + kept_text(spec) + ". The other "
            "orders of the group then still ship in this step as these rules let them: the group does not wait for "
            "an order that they keep back, which stays in its group and, as any order, is ready or not at the start "
            "of each later shipping step by the shipping rule.",
        ]
        meets = []
        if spec.has("holds"):
            meets.append("An order in the state `HELD` is in no group, and it keeps no order of its customer from "
                         "shipping; once it is released, it is in its group again (see Holds).")
        if spec.has("due") and spec.param("due", "late") == "CLOSE":
            meets.append("A late order that closes ships its picked units in the tally step whatever its group, "
                         "and then it terminates and leaves its group (see Due ticks).")
        if meets:
            text.append(" ".join(meets))
        return "\n\n".join(text)

    def ship_rules(self, spec, p):
        return ["An order of a customer ships only when the other orders of its group can ship too (see "
                "Consolidation)."]

    def order_report_fields(self, spec, p):
        return ["`<grouped>` is the number of shipping steps in which its group kept it from shipping (see "
                "Consolidation)"]

    def order_tokens(self, gen, p, order, focus):
        return customer_token(gen, order, focus)
