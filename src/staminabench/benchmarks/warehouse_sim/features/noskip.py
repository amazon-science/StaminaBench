"""Noskip (see engine/features/noskip.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange


def who_text(p) -> str:
    if p["who"] == "ALL":
        return ("A blocked item is blocked for every order allocated after that in the step, whatever its priority: "
                "a line of such an order may not take units of the item, and no lot of the item offers it any "
                "unit. A block holds at once, also for the lines of the same order that the simulator takes after "
                "the line that made it: such a line is short when the lots that it may use, without the lots of the "
                "blocked items, offer it fewer units than its need.")
    return ("A blocked item is blocked only for the orders of a less urgent priority than an order that blocked it. "
            "The block level of the item is the smallest priority among the orders that blocked it so far in the "
            "step, counting every order whose line was short of the item, also when the item was blocked already "
            "and no event was written. A line of an order allocated later in the step may not take units of the "
            "item when the priority of its order is larger than the block level, and then no lot of the item "
            "offers it any unit. A line of an order whose priority is the block level or smaller takes units of "
            "the item as usual, so that a block changes nothing for the lines of the same order that the simulator "
            "takes after the line that made it.")


class NoskipDef(FeatureDef):
    NAME = "noskip"
    TITLE = "No overtaking"
    ADDED = "An order can no longer overtake, in an allocation step, an earlier order that was short of an item"
    RESTRICTS_LOTS = True

    def sample_params(self, spec, rnd):
        return {"who": rnd.choice(("ALL", "LOWER"))}

    def param_changes(self, spec, p, rnd):
        who = "LOWER" if p["who"] == "ALL" else "ALL"
        return [ParamChange("who", who, "A blocked item is now blocked only for the orders of a less urgent "
                                        "priority" if who == "LOWER" else
                            "A blocked item is now blocked for every order allocated after it in the step")]

    def section(self, spec, p):
        paragraphs = [
            "In an allocation step, an order may not overtake an earlier order on an item of which that order was "
            "short. Right after the allocation of an order, after its `ALLOC` events, the simulator takes its "
            "lines in line order. A line is short of its item when its need is 1 or more and the units that it can "
            "take at that moment, as the Allocation section defines them, are fewer than its need. A line that is "
            "short blocks its item for the rest of the step. When the item was not blocked yet in this step, the "
            "simulator writes `BLOCK <item> <order>`, with the order of the line; when it was blocked already, no "
            "event is written, so that `BLOCK` is written at most once per item in a step. " + who_text(p),
            "Every allocation step begins with no item blocked, and blocks end with the step. An order that takes "
            "no part in the allocation step blocks nothing, and a line whose need is 0 is never short.",
        ]
        meetings = []
        if spec.has("caps"):
            meetings.append("Whether a line is short depends only on the units it can take after the allocation of "
                            "its order, not on its cap: a line that its cap kept from taking all its need is short "
                            "only when the lots of its item offer it fewer units than its need (see Caps).")
        if spec.has("reserve"):
            meetings.append("A line may not take units of an item blocked for its order at all, not even the units "
                            "that lots hold for a reservation of its own order. The units that lots hold for other "
                            "orders are not offered to the line, so that they count as missing when the simulator "
                            "checks whether it is short (see Reservations).")
        if spec.has("subs"):
            meetings.append("A line blocks the item of the line, and a block is on the lots of the blocked item: no "
                            "lot of a blocked item offers any unit to a line of an order for which it is blocked, "
                            "also when the line takes the item as a substitute of its own item, and a line of a "
                            "blocked item can still take units from the lots of its substitutes that are not blocked "
                            "for its order (see Substitutes). Whether a line is short counts the units that the lots "
                            "of its substitutes offer it, as the Allocation section says.")
        if spec.has("nomix"):
            meetings.append("Under Single lot, the line chooses its lot again for this check, by the rule of Single "
                            "lot, with the lots and their offers as they are at that moment, after the allocation of "
                            "its order: the units that it can take are those that this lot offers it. This lot need "
                            "not be the lot that the line took units from, which may offer it nothing any more, and a "
                            "line can be short also when several lots together would offer it its whole need (see "
                            "Single lot).")
        if spec.has("lineorder"):
            meetings.append("The simulator checks the lines of an order in line order, whatever the order in which "
                            "they were allocated (see Line ranking).")
        if meetings:
            paragraphs.append(" ".join(meetings))
        return "\n\n".join(paragraphs)

    def events(self, spec, p):
        return [Event("BLOCK", "item, order", "A line of the order was short of the item after its allocation, and "
                                              "the item is blocked for the rest of the allocation step.")]

    def lot_rules(self, spec, p):
        return ["A line may not take units of an item that is blocked for its order (see No overtaking)."]

    def item_report_fields(self, spec, p):
        return ["`<blocks>` is the number of `BLOCK` events of the item"]
