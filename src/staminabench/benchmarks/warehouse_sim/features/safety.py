"""Safety (see engine/features/safety.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import units_text


def protected_text(p) -> str:
    return "priority 3" if p["protect"] == "P3" else "priority 2 or 3"


def split_text(p) -> str:
    if p["split"] == "FIRST":
        return ("The reserve is held by these lots in the order of the lot policy: the first lot in that order holds "
                "as many units of the reserve as it can, then the next one, and so on.")
    return ("The reserve is held by these lots in the reverse of the order of the lot policy: the last lot in that "
            "order, the one that the line would take units from last, holds as many units of the reserve as it "
            "can, then the lot before it, and so on.")


def example_text(p) -> str:
    if p["split"] == "FIRST":
        holds, offers = "the first lot holds 2 units of the reserve and the second none", "1 unit and the second 1"
    else:
        holds, offers = "the second lot holds 1 unit of the reserve and the first 1 unit", "2 units and the second none"
    return (f"As an example, which need not use the reserve of this warehouse: with a reserve of 2 units and two "
            f"such lots, the first in the order of the lot policy with 3 free units and the second with 1, {holds}, "
            f"so that the first offers the line {offers}.")


def taking_text(spec) -> str:
    """How a protected line takes units while the split changes: lot by lot, with the offers at that moment, so that
    the units that it takes can differ from the sum of the offers when it began."""
    text = ("So while a protected line takes units lot by lot, a lot can offer it more or fewer units than it did "
            "when the line began, after the line took units from the lots before it. The line takes from each lot "
            "as many units as the lot offers when the line comes to it, up to the units that it has still to take.")
    if spec.fill == "PARTIAL":
        return text + (" By the fill rule `PARTIAL`, the line goes on in this way until it has taken its need, or "
                       "its target when the fill rule gives it one, or no lot is left, so that it can take more units "
                       "than the sum of the offers when it began, or fewer.")
    return text + (f" By the fill rule `{spec.fill}`, whether the line can take its whole need, or its target when "
                   "the fill rule gives it one, is judged by the sum of the offers before it takes units, as the fill "
                   "rule says. The line then takes these units in this way, so that it can end with fewer units than "
                   "it was to take, and its other units stay needed.")


class SafetyDef(FeatureDef):
    NAME = "safety"
    TITLE = "Safety stock"
    ADDED = "The lots now keep a safety stock of every item from orders of low priority"
    RESTRICTS_LOTS = True

    def sample_params(self, spec, rnd):
        return {"keep": rnd.randint(1, 3), "protect": rnd.choice(("P3", "P2")), "split": rnd.choice(("FIRST", "LAST"))}

    def param_changes(self, spec, p, rnd):
        protect = "P2" if p["protect"] == "P3" else "P3"
        split = "LAST" if p["split"] == "FIRST" else "FIRST"
        keep = rnd.choice([k for k in (1, 2, 3) if k != p["keep"]])
        return [
            ParamChange("protect", protect, "The safety stock is now kept from the orders of "
                        + protected_text({"protect": protect})),
            ParamChange("split", split, "The safety stock is now held by the first lots in the order of the lot "
                        "policy" if split == "FIRST" else
                        "The safety stock is now held by the last lots in the order of the lot policy"),
            ParamChange("keep", keep, f"The safety stock of every item is now {units_text(keep)} instead of "
                                      f"{units_text(p['keep'])}"),
        ]

    def section(self, spec, p):
        keep = units_text(p["keep"])
        first = (f"The warehouse keeps a safety stock of {keep} of every item, which only orders of a more urgent "
                 f"priority may take: a line of an order of {protected_text(p)} is a protected line, and it may take "
                 "only the units of its item above that reserve. The priority that counts is the priority of the "
                 "order at the moment the lots offer units. A line of an order of any other priority is offered "
                 "units as if there were no reserve.")
        second = " ".join([
            f"For a protected line, the reserve of {keep} is split over the lots that the line can take units from "
            "by the other rules: the lots of its item that have free units and that it may use.",
            split_text(p),
            "A lot can hold at most its free units, and the lots together hold the whole reserve when their free "
            "units allow it. Each of these lots offers the line its free units minus the units of the reserve that "
            "it holds, so that these lots together offer the line their free units minus "
            f"{keep}, or none when they have {keep} or fewer.",
            example_text(p),
            "The split is made anew each time a lot offers units to a protected line, with the lots as they are at "
            "that moment, after the tasks that were created before.",
            taking_text(spec),
        ] + (["Every item keeps its own reserve, also when it is a substitute (see Substitutes): a lot of a "
              "substitute of the line's item offers a protected line only units above the reserve of the "
              f"substitute, the {keep} of that item split in the same way over the lots of the substitute that "
              "have free units and that the line may use."] if spec.has("subs") else []) + (["The reserve is split over all these lots, before the line chooses the one lot that it takes units "
              "from (see Single lot)."] if spec.has("nomix") else []) + (["The units that a lot holds for "
              "reservations (see Reservations) are free units for the split, so that a lot whose free units are all "
              "held for reservations of other orders can still hold units of the reserve. A lot offers a protected "
              "line its free units minus the units of the reserve that it holds and minus the units that it holds "
              "for reservations whose name is not the name of the line's order, or none when that is less than 1."]
             if spec.has("reserve") else []))
        return "\n\n".join([first, second])

    def lot_rules(self, spec, p):
        return [f"A lot may offer a line of an order of {protected_text(p)} fewer units than its free units (see "
                "Safety stock)."]

    def shape(self, gen, p, focus):
        if focus:
            for order in gen.orders:
                if gen.chance(0.3):
                    order.prio = 3
