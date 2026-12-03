"""Quarantine (see engine/features/quarantine.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import ticks_text


def which_text(p) -> str:
    if p["which"] == "ALL":
        return ("Every lot that a RECEIVE command creates is in quarantine from its creation, whatever its key `qc`: "
                "the key only says whether the lot fails.")
    return ("A lot that a RECEIVE command with the key `qc` creates is in quarantine from its creation. A lot whose "
            "RECEIVE command has no key `qc` is never in quarantine.")


def others_text(spec, p) -> str:
    """The sentences on lots that no RECEIVE command of the workload creates."""
    text = []
    if spec.has("cancel") and spec.param("cancel", "restock") == "NEW":
        text.append("A lot that a cancelled order puts back in stock is never in quarantine.")
    if spec.has("reorder"):
        text.append("A lot that arrives from the supplier (see Reorder) is the lot of a RECEIVE command without the "
                    "key `qc`, so that it " + ("is in quarantine and passes."
                                               if p["which"] == "ALL" else "is never in quarantine."))
    return " ".join(text)


class QuarantineDef(FeatureDef):
    NAME = "quarantine"
    TITLE = "Quarantine"
    ADDED = ("Received lots are now in quarantine for some ticks before lines can take units from them, and a "
             "RECEIVE command can say that its lot fails the quarantine")
    RESTRICTS_LOTS = True

    def sample_params(self, spec, rnd):
        return {"which": rnd.choice(("ALL", "KEYED")), "ticks": rnd.randint(2, 5)}

    def param_changes(self, spec, p, rnd):
        which = "KEYED" if p["which"] == "ALL" else "ALL"
        ticks = rnd.choice([t for t in range(2, 6) if t != p["ticks"]])
        return [
            ParamChange("which", which, "Every received lot is now in quarantine" if which == "ALL" else
                        "Only the lots of RECEIVE commands with the key `qc` are now in quarantine"),
            ParamChange("ticks", ticks, f"A quarantine now lasts {ticks_text(ticks)}"),
        ]

    def section(self, spec, p):
        first = " ".join(s for s in [
            which_text(p), f"A lot created at tick t stays in quarantine until tick t + {p['ticks']}. A lot in "
            "quarantine offers no unit to any line, so that it has no reserved units; its units are units on hand of "
            "its item.", others_text(spec, p)] if s)
        after = " and after the lots that expire at that tick" if spec.has("expiry") else ""
        paragraphs = [
            first,
            f"In the completion step of tick t + {p['ticks']}, after the busy pickers{after}, the quarantine of the "
            "lot ends; when the quarantine of several lots ends at the same tick, they are taken one after another "
            "in the order of their numbers. A lot whose RECEIVE command has `qc=fail` fails: all its free units, "
            "which are all its units on hand, are scrapped, that is, taken off its units on hand, and the simulator "
            "writes `FAILED <lot> <units>`, with the number of units scrapped, which can be 0. A lot that failed "
            "offers no unit to any line for the rest of the run. Every other lot passes: the simulator writes "
            "`CLEARED <lot>`, and from then on the lot offers its free units like any other lot, from the "
            "allocation step of that tick on.",
        ]
        if spec.has("expiry"):
            paragraphs.append(
                "A lot in quarantine expires at its expiry tick like any other lot (see Expiry), and its free units "
                "are scrapped then. It stays in quarantine all the same, and it fails or passes at the end of its "
                "quarantine with the units it has left; an expired lot that passes still offers no unit.")
        return "\n\n".join(paragraphs)

    def receive_keys(self, spec, p):
        return [("qc=<result>", "The key `qc`, when present, is `pass` or `fail` (see Quarantine).")]

    def events(self, spec, p):
        return [Event("CLEARED", "lot", "The lot passed its quarantine."),
                Event("FAILED", "lot, units", "The lot failed its quarantine, and the units of it were scrapped.")]

    def lot_rules(self, spec, p):
        return ["A line may not take units from a lot in quarantine or from a lot that failed its quarantine (see "
                "Quarantine)."]

    def step_notes(self, spec, p):
        return {"COMPLETION": ["Then the quarantine of the lots whose quarantine ends at tick t ends (see "
                               "Quarantine)."]}

    def report_lines(self, spec, p):
        return ["`QUARANTINE <cleared> <failed> <scrapped>`, where cleared is the number of `CLEARED` events, failed "
                "the number of `FAILED` events and scrapped the number of units that the `FAILED` events scrapped."]

    def receive_tokens(self, gen, p, receipt, focus):
        if gen.chance(0.6 if focus else 0.25):
            return ["qc=fail" if gen.chance(0.45) else "qc=pass"]
        return []
