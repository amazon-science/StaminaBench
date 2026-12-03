"""Quotas (see engine/features/quotas.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list, units_text


def hard_fill_text(spec) -> str:
    """How the fill rule in force meets the quota left (HARD)."""
    if spec.fill == "PARTIAL":
        return ("The fill rule is `PARTIAL`, so a line that the quota keeps from taking its whole need takes what "
                "the quota leaves it, and its other units stay needed.")
    if spec.fill == "LINE":
        return ("The fill rule is `LINE`, so a line whose need is more than the units that it can take under the "
                "quota takes nothing in this step.")
    text = ("The fill rule is `ORDER`, so an order takes units only when each of its lines can take its whole need "
            "under the quota left at the start of the allocation of the order.")
    if spec.has("subs"):
        text += (" Each line is checked as if the other lines of the order took nothing, also when two of them can "
                 "take units of the same item (see Substitutes); then the lines take their units in turn, each as "
                 "many as the lots and the quota left let it, up to its need.")
    return text


class QuotasDef(FeatureDef):
    NAME = "quotas"
    TITLE = "Quotas"
    ADDED = "Each item now has a quota of units that one allocation step can allocate"
    RESTRICTS_LOTS = True

    def sample_params(self, spec, rnd):
        return {"quota": rnd.randint(2, 5), "mode": rnd.choice(("HARD", "SOFT")),
                "exempt": rnd.choice(("NONE", "URGENT"))}

    def param_changes(self, spec, p, rnd):
        mode = "SOFT" if p["mode"] == "HARD" else "HARD"
        exempt = "URGENT" if p["exempt"] == "NONE" else "NONE"
        quota = rnd.choice([v for v in range(2, 6) if v != p["quota"]])
        return [
            ParamChange("mode", mode, "Once the quota of an item is used up, only the orders allocated after that "
                                      "take nothing of it, and a line may take units beyond the quota"
                        if mode == "SOFT" else "A line now takes at most the quota left of an item"),
            ParamChange("exempt", exempt, "The lines of orders of priority 1 are now not limited by the quotas"
                        if exempt == "URGENT" else "The lines of orders of priority 1 are now limited by the quotas "
                                                   "too"),
            ParamChange("quota", quota, f"The quota of an item is now {units_text(quota)} per allocation step, "
                                        f"instead of {units_text(p['quota'])}"),
        ]

    def section(self, spec, p):
        q = p["quota"]
        lot_item = (", whatever the item of the line, so that the units that a line takes from the lots of a "
                    "substitute count for the substitute (see Substitutes)" if spec.has("subs") else "")
        used = (f"Each item has a quota of {units_text(q)} per allocation step. The units of an item allocated in "
                "an allocation step are the sum of the units of the `ALLOC` events of that step whose lot is a lot "
                f"of the item{lot_item}; they are 0 at the start of every allocation step.")
        if p["mode"] == "HARD":
            rule = (f"In one allocation step, at most {units_text(q)} of an item are allocated. The quota left of an "
                    f"item is {q} minus its units allocated in the step, or 0 when that is less than 0. Each lot "
                    "offers a line at most the quota left of the lot's item at that moment, and the units that a "
                    "line can take from the lots of one item are, in all, at most the quota left of that item. As "
                    "the line takes its units lot by lot, each `ALLOC` lowers the quota left for the next lots and "
                    "the next lines. " + hard_fill_text(spec))
        else:
            subs = (" This holds also when the item is a substitute of the line's item, and a line whose own item "
                    "has its quota used up can still take units from the lots of its substitutes whose quotas are not "
                    "used up (see Substitutes)." if spec.has("subs") else "")
            rule = (f"The quota of an item is used up when its units allocated in the step are {q} or more. Whether "
                    "it is used up is checked when the allocation of an order begins: when the quota of an item is "
                    "used up at that moment, the lines of the order may not take units of the item. The lots of the "
                    "item are then not among the lots that these lines can take units from, whatever their free "
                    f"units, and they offer them no unit.{subs} An order whose allocation begins while the quota of "
                    "an item is not used up takes units of the item as the other rules say, even beyond the quota, so "
                    "that more units of an item than its quota can be allocated in one step; the orders allocated "
                    "after it then take nothing of the item.")
            if spec.has("roundrobin"):
                rule += (" Under `ROUND`, each turn of an order is an allocation of the order for this rule (see "
                         "Round robin): whether the quota of an item is used up is checked when each turn begins, "
                         "and a turn that begins before the quota is used up can take units beyond it.")
        text = [used, rule]
        others = []
        if p["exempt"] == "URGENT":
            others.append("The lines of the orders whose priority is 1, the priority that they have at that "
                          "moment, are not limited by the quotas: they take units as if there were no quota. Their "
                          "units count in the units allocated in the step all the same.")
        targets = [title for name, title in (("caps", "Caps"), ("prorata", "Pro-rata"), ("roundrobin", "Round robin"))
                   if spec.has(name)]
        if targets:
            others.append(f"The fill rule compares the target of a line (see {and_list(targets)}) with the units that "
                          "it can take under the quota.")
        if spec.has("noskip"):
            others.append("The units that a line can take, which No overtaking compares with its need, are those "
                          "that the quota lets it take, so that a line that the quota keeps from taking its whole "
                          "need is short.")
            if p["mode"] == "SOFT":
                turn = (", or right after a turn under `ROUND`," if spec.has("roundrobin") else "")
                began = " or turn" if spec.has("roundrobin") else ""
                others.append("When No overtaking checks the lines of an order right after its allocation"
                              f"{turn} the quota of an item counts as used up only when it was used up when that "
                              f"allocation{began} began: the units that the order took in it do not make its lines "
                              "short.")
        if spec.has("reserve"):
            others.append("Units that a lot holds for a reservation of the line's order are offered under the "
                          "quota like any other units (see Reservations).")
        if others:
            text.append(" ".join(others))
        return "\n\n".join(text)

    def lot_rules(self, spec, p):
        urgent = p["exempt"] == "URGENT"
        if p["mode"] == "HARD":
            return [f"A lot offers a line{' of an order of priority 2 or 3' if urgent else ''} at most the quota left "
                    f"of the lot's item, and {'such a' if urgent else 'a'} line takes at most the quota left of each "
                    "item in an allocation step (see Quotas)."]
        return [f"A line of an order may not take units of an item whose quota is used up when the allocation of the "
                f"order begins{', unless the order has priority 1' if urgent else ''} (see Quotas)."]

    def item_report_fields(self, spec, p):
        return [f"`<quota>` is the number of allocation steps at whose end the units of the item allocated in the "
                f"step were {p['quota']} or more (see Quotas)"]
