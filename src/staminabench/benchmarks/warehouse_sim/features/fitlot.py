"""Fitlot (see engine/features/fitlot.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.features.smalllot import more_lots
from staminabench.benchmarks.warehouse_sim.texts import and_list, lots_kept_out

CHOICES = {
    "BEST": "the fewest free units first, and lots with equally many free units in the order of their numbers, the "
            "smallest first",
    "FIRST": "in the order of their numbers, the smallest first, whatever their free units",
}


def fits_text(spec) -> str:
    """The definition of a lot that fits a line; with rules that keep lots out of the lots that a line can take units
    from, only those lots can fit."""
    if lots_kept_out(spec):
        return ("A lot fits a line when it is one of the lots that the line can take units from and its free units are "
                "at least the line's need.")
    return "A lot fits a line when its free units are at least the line's need."


def short_text(p) -> str:
    if p["short"] == "SPLIT":
        return ("When none of them fits the line, the line takes units from all of them in this order, the most free "
                "units first, from each as many as it offers, as usual.")
    return ("When none of them fits the line, the line can take no unit: it takes nothing, whatever the fill rule, "
            "and all its need stays needed.")


def fewer_text(spec) -> str:
    """The sentence on a lot that fits but offers the line fewer units than its need."""
    why = []
    if spec.has("safety"):
        why.append("the units of the reserve that it holds for a protected line (see Safety stock)")
    if spec.has("reserve"):
        why.append("the units that it holds for reservations of other orders, which count among its free units here "
                   "(see Reservations)")
    if spec.has("quotas") and spec.param("quotas", "mode") == "HARD":
        why.append("the quota left of its item (see Quotas)")
    if not why:
        return ""
    still = ("without Single lot, the line would still take units only from that lot, but in this warehouse the "
             "line first chooses its lot as Single lot says, as said below" if spec.has("nomix") else
             "the line still takes units only from that lot")
    return (f" A lot that fits can offer the line fewer units than its need, or none, because of "
            f"{and_list(why, 'or')}: {still}.")


def meeting_texts(spec, p) -> str:
    texts = []
    if spec.has("safety"):
        texts.append("When Safety stock splits its reserve for a protected line, it ranks the lots by this rule, with "
                     "the line's need and the free units of the lots at the moment of the split.")
    givers = [giver for name, giver in (("caps", "the cap (see Caps)"),
                                        ("prorata", "its share under `PRORATA` (see Pro-rata)"),
                                        ("roundrobin", "the quantum under `ROUND` (see Round robin)"))
              if spec.has(name)]
    if givers:
        texts.append("A lot fits a line by the line's whole need, also when "
                     f"{and_list(givers, 'or')} gives the line a smaller target.")
    if spec.has("subs"):
        after = ("" if spec.param("subs", "order") == "MIXED" else
                 ", so that the line takes units from a lot of a substitute alone when none of the lots of its own "
                 "item that it can take units from fits it and a lot of a substitute does")
        texts.append("The lots that the line can take units from include the lots of the substitutes of its item, in "
                     f"the order that Substitutes gives, and the first lot that fits is the first in that order{after}.")
    if spec.has("nomix"):
        rest = ("the line takes units from it whether it fits or not" if p["short"] == "SPLIT" else
                "when the chosen lot does not fit the line, the line can take no unit and takes nothing")
        texts.append("With Single lot, the line first chooses its one lot as Single lot says, with the lots in the "
                     f"order of this lot policy, and the rules above then look only at the chosen lot: {rest}.")
    return "".join(" " + t for t in texts)


class FitlotDef(FeatureDef):
    NAME = "fitlot"
    TITLE = "Fitting lots"
    LOT_POLICIES = ("FIT",)
    ADDED = ("The new lot policy `FIT`, which first looks for a single lot that can give a line its whole need, is "
             "added, and it is now the lot policy")

    def sample_params(self, spec, rnd):
        return {"choice": rnd.choice(("BEST", "FIRST")), "short": rnd.choice(("SPLIT", "WAIT"))}

    def param_changes(self, spec, p, rnd):
        if spec.lots != "FIT":
            return []
        choice = "FIRST" if p["choice"] == "BEST" else "BEST"
        short = "WAIT" if p["short"] == "SPLIT" else "SPLIT"
        return [
            ParamChange("choice", choice, "The lot policy `FIT` now takes the lot that fits with the smallest number"
                        if choice == "FIRST" else "The lot policy `FIT` now takes the lot that fits with the fewest "
                                                  "free units"),
            ParamChange("short", short, "Under the lot policy `FIT`, a line that no lot fits now takes nothing"
                        if short == "WAIT" else "Under the lot policy `FIT`, a line that no lot fits now takes units "
                                                "from the lots with the most free units first"),
        ]

    def section(self, spec, p):
        if p["short"] == "WAIT":
            short = "When none can, the line takes nothing."
        elif spec.has("nomix"):
            short = ("When none can, the line takes units from the one lot that Single lot chooses, with the lots in "
                     "the order of their free units, the most first.")
        else:
            short = "When none can, the line takes units from several lots, the most free units first."
        return ("With this section, the lot policy can also be `FIT`, which takes the units of a line from a single "
                f"lot that can give its whole need, when one can. {short} The Allocation section gives the lot policy "
                "in force and its rules.")

    def lot_policy_text(self, spec, p):
        return (
            "The lot policy is `FIT`, which looks for a lot that can give a line its whole need on its own. "
            + fits_text(spec) + " Whenever the lots are ranked for a line, they "
            "are ranked with the line's need and their free units at that moment, after the tasks created before in "
            f"the step: first the lots that fit the line, {CHOICES[p['choice']]}, then the lots that do not fit it, "
            "the most free units first, and lots with equally many free units in the order of their numbers, the "
            "smallest first. When at least one of the lots that the line can take units from fits it, the line takes "
            "units only from the first of them in this order that fits it: the units that the line can take are then "
            "the units that this lot offers it, and when it takes units, it takes them all from this lot. "
            + short_text(p) + " When the line takes units, the lots are ranked once, when it begins, and the line "
            "keeps that order and that choice while it takes units, even though its need goes down."
            + fewer_text(spec) + meeting_texts(spec, p))

    def shape(self, gen, p, focus):
        if focus:
            more_lots(gen)
