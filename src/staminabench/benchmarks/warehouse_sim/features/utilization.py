"""Utilization (see engine/features/utilization.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list, quoted

STARTS = ("ZERO", "FIRST")
BASES = ("RUN", "DUTY")
FIELDS = "<ticks> <duty> <busy> <idle> <rate>"
OFF_DUTY = ("AWAY", "OFF")  # the picker states of breaks and shifts


def picker_states(spec):
    """The picker states that the features of `spec` add."""
    from staminabench.benchmarks.warehouse_sim.features import active  # here, as the registry imports this module
    return [s for d, p in active(spec) for s, _ in d.picker_states(spec, p)]


def start_text(p) -> str:
    if p["start"] == "ZERO":
        return "every tally step counts for every picker, from tick 0 on."
    return ("a tally step counts for a picker from the tick of its first `PICK` event on: the tally steps of the "
            "ticks before it do not count for the picker, and for a picker that has no `PICK` event in the run no tally "
            "step counts.")


def duty_text(spec) -> str:
    states = picker_states(spec)
    off = [s for s in OFF_DUTY if s in states]
    if not off:
        text = "A picker is on duty in every tally step, so that its duty equals its ticks."
    else:
        text = (f"In this section, a picker is on duty in a tally step unless it is {and_list(quoted(off), 'or')} "
                "at that moment, whatever other sections call on duty.")
    others = [s for s in states if s not in OFF_DUTY]
    if others:
        text += (f" A picker that is {and_list(quoted(others), 'or')} is on duty, and it counts in neither busy nor "
                 "idle.")
    if spec.has("due") and spec.param("due", "late") == "CLOSE":
        text += (" A picker whose task is dropped later in the tally step, when a late order closes (see Due ticks), "
                 "counts by its state before the drop.")
    return text


def rate_text(p) -> str:
    if p["base"] == "RUN":
        return "the busy share of the ticks in percent, rounded down, ⌊busy × 100 / ticks⌋, and `-` when ticks is 0"
    return "the busy share of the duty in percent, rounded down, ⌊busy × 100 / duty⌋, and `-` when duty is 0"


class UtilizationDef(FeatureDef):
    NAME = "utilization"
    TITLE = "Utilization"
    ADDED = "The report now gives the utilization of every picker"

    def sample_params(self, spec, rnd):
        return {"start": rnd.choice(STARTS), "base": rnd.choice(BASES)}

    def param_changes(self, spec, p, rnd):
        start = "FIRST" if p["start"] == "ZERO" else "ZERO"
        base = "DUTY" if p["base"] == "RUN" else "RUN"
        changes = [ParamChange("start", start,
                               "The utilization of a picker now counts the tally steps from the tick of its first "
                               "`PICK` event, instead of from tick 0" if start == "FIRST" else
                               "The utilization of a picker now counts the tally steps from tick 0, instead of from "
                               "the tick of its first `PICK` event")]
        if any(s in OFF_DUTY for s in picker_states(spec)):  # otherwise the duty is the ticks
            changes.append(ParamChange("base", base,
                                       "The utilization rate of a picker is now its busy ticks over its duty, instead "
                                       "of over all its ticks" if base == "DUTY" else
                                       "The utilization rate of a picker is now its busy ticks over all its ticks, "
                                       "instead of over its duty"))
        return changes

    def section(self, spec, p):
        return "\n\n".join([
            "The simulator counts how the pickers spend the tally steps. In every tally step, at the moment when the "
            "busy ticks of the pickers grow, at the start of the tally step and before any rule of the tally step "
            "changes the state of a picker, it looks at the state of each picker; " + start_text(p) + " For each picker, ticks is the number of tally steps that count for "
            "it, duty is the number of those in which it was on duty, busy the number of those in which it was "
            "`BUSY`, and idle the number of those in which it was `IDLE`. " + duty_text(spec),
            f"The report has a line per picker, in picker order, `UTIL <picker> {FIELDS}`, and then a line "
            f"`UTIL ALL {FIELDS}`, whose ticks, duty, busy and idle are the sums of those of all the pickers. In each "
            f"line, rate is {rate_text(p)}.",
        ])

    def step_notes(self, spec, p):
        return {"TALLY": ["The pickers count the tally step for their utilization when their busy ticks grow, at the "
                          "start of the step (see Utilization)."]}

    def report_lines(self, spec, p):
        return [f"The utilization lines `UTIL <picker> {FIELDS}`, one per picker in picker order, and then "
                f"`UTIL ALL {FIELDS}` (see Utilization)."]
