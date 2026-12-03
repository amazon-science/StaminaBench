"""Nomix (see engine/features/nomix.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange


def choice_text(p) -> str:
    if p["mode"] == "ONE":
        return ("The line chooses the first of these lots in the order of the lot policy that offers it 1 unit or "
                "more.")
    short = ("the lot that offers it the most units, and of lots that offer equally many, the first in the order of "
             "the lot policy" if p["short"] == "MOST" else
             "the first of these lots in the order of the lot policy that offers it 1 unit or more")
    return ("The line chooses the first of these lots in the order of the lot policy that offers it its whole need. "
            f"When none offers it its whole need, the line chooses {short}.")


def subs_order_text(spec) -> str:
    """With substitutes, the order in which the line goes through the lots is the order that Substitutes gives."""
    if not spec.has("subs"):
        return ""
    if spec.param("subs", "order") == "AFTER":
        order = ("first the lots of the line's own item, in the order of the lot policy, then the lots of each "
                 "substitute in turn, in the order in which they became its substitutes, the lots of each in the "
                 "order of the lot policy")
    else:
        order = "all of them together in the order of the lot policy, whatever their items"
    return (" The lots that the line can take units from include the lots of the substitutes of its item, and the "
            f"order of the lot policy here is the order that Substitutes gives to all these lots: {order}.")


def fill_text(spec) -> str:
    if spec.fill == "PARTIAL":
        return ("With the fill rule `PARTIAL`, the line takes from the chosen lot as many units as that lot offers "
                "it, up to its need, and its other units stay needed, even when other lots have free units.")
    if spec.fill == "LINE":
        return ("With the fill rule `LINE`, the line can take its whole need only when the chosen lot offers it its "
                "whole need; otherwise it takes nothing in this step, even when several lots together could give it "
                "its whole need.")
    return ("With the fill rule `ORDER`, the order takes units only when the chosen lot of every one of its lines "
            "that need units offers that line its whole need; otherwise no line of the order takes anything in "
            "this step.")


def retake_text(spec) -> str:
    """Under the fill rule ORDER, the check is made on the lots before the order takes anything, and each line
    chooses its lot again when it takes."""
    if spec.fill != "ORDER":
        return ""
    need = "target" if spec.has("caps") else "need"
    return (" When the order then takes units, its lines take them one after another, and each line chooses its lot "
            "again at that moment, by the same rule, with the lots and their offers as the lines before it in this "
            f"allocation left them: it takes from that lot as many units as the lot offers it, up to its {need}, also "
            f"when that is less than its {need}.")


def caps_text(spec, p) -> str:
    """With caps: the fill rule works on the target of the line; WHOLE still chooses the lot by the need."""
    if not spec.has("caps"):
        return ""
    if spec.fill == "PARTIAL":
        fill = "the line takes from the chosen lot as many units as that lot offers it, up to its target"
    elif spec.fill == "LINE":
        fill = "the line takes its target only when the chosen lot offers it its whole target"
    else:
        fill = ("the order takes units only when the chosen lot of every one of its lines that need units offers "
                "that line its whole target")
    text = f"With caps, the fill rule works on the target of the line instead of its need (see Caps): {fill}."
    if p["mode"] == "WHOLE":
        text += (" The line still chooses its lot by its whole need, not by its target: it chooses the first lot "
                 "that offers it its whole need, as said above, even when a lot before it offers it its whole "
                 "target.")
    return " " + text


class NomixDef(FeatureDef):
    NAME = "nomix"
    TITLE = "Single lot"
    ADDED = "A line now takes units from a single lot in each allocation"
    RESTRICTS_LOTS = True

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(("ONE", "WHOLE")), "short": rnd.choice(("MOST", "FIRST"))}

    def param_changes(self, spec, p, rnd):
        mode = "WHOLE" if p["mode"] == "ONE" else "ONE"
        changes = [ParamChange("mode", mode,
                               "A line now takes units from the first lot that offers its whole need, when there is "
                               "one" if mode == "WHOLE" else
                               "A line now takes units from the first lot that offers it any unit")]
        if p["mode"] == "WHOLE" and spec.fill == "PARTIAL":
            short = "FIRST" if p["short"] == "MOST" else "MOST"
            changes.append(ParamChange("short", short,
                                       "A line that no lot offers its whole need now takes units from the lot that "
                                       "offers the most" if short == "MOST" else
                                       "A line that no lot offers its whole need now takes units from the first lot "
                                       "that offers it any unit"))
        return changes

    def section(self, spec, p):
        return "\n\n".join([
            " ".join([
                "In each allocation, a line takes units from a single lot. Of the lots that it can take units from, "
                "with the units that each of them offers it by the other rules of Allocation, the line chooses one, "
                "as said below, and it may take units only from that lot. The units that the line can take are the "
                "units that the chosen lot offers it, and when it takes units, it takes them all from that lot, in "
                "one take" + (", which Split tasks can split into several tasks" if spec.has("splitpick") else "")
                + ". A line that no lot offers any unit chooses no lot and can take nothing.",
                choice_text(p) + subs_order_text(spec),
                "The need, the lots and their offers are those at the moment the line is allocated, after the "
                "allocations before it in the step.",
            ]),
            fill_text(spec) + caps_text(spec, p) + retake_text(spec),
        ])

    def lot_rules(self, spec, p):
        return ["A line takes units from one lot only, and the units that it can take are the units that this lot "
                "offers it (see Single lot)."]
