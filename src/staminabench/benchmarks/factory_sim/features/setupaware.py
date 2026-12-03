"""Setup-aware dispatch (see engine/features/setupaware.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange

BLANKS = ("MATCH", "NEXT", "OTHER")  # what a machine without a family is in the machine choice

BLANK_SUMMARIES = {
    "MATCH": "A machine that has no family now matches every job in the machine choice of the dispatch step",
    "NEXT": ("A machine that has no family now comes second in the machine choice of the dispatch step, after the "
             "machines of the family of the job and before the machines of other families"),
    "OTHER": ("A machine that has no family now counts as a machine of another family in the machine choice of the "
              "dispatch step"),
}


def restricted(spec) -> bool:
    from staminabench.benchmarks.factory_sim.features import active
    return any(d.RESTRICTS_MACHINES for d, _ in active(spec))


def observable(spec, old: str, new: str) -> bool:
    """Whether a change of `blank` from `old` to `new` can change a machine choice. Under the LOWEST choice the
    machines without a family come last in machine order, so MATCH and NEXT pick alike; under the IDLE choice they
    have been idle since tick 0, the longest, so NEXT and OTHER pick alike. A down machine that is passed over and
    then counts as idle since its repair, or a maintenance that takes the family of a machine away, breaks both."""
    if spec.has("breakdowns") or (spec.has("maintenance") and spec.param("maintenance", "clear")):
        return True
    alike = {"MATCH", "NEXT"} if spec.machine_pick == "LOWEST" else {"NEXT", "OTHER"}
    return {old, new} != alike


class SetupawareDef(FeatureDef):
    NAME = "setupaware"
    TITLE = "Setup-aware dispatch"
    REQUIRES = ("setups",)
    ADDED = "In the dispatch step, a job now prefers an idle machine whose family is the family of the job"

    def sample_params(self, spec, rnd):
        return {"blank": rnd.choice(BLANKS)}

    def param_changes(self, spec, p, rnd):
        return [ParamChange("blank", new, BLANK_SUMMARIES[new]) for new in BLANKS
                if new != p["blank"] and observable(spec, p["blank"], new)]

    def section(self, spec, p):
        blank = {
            "MATCH": "A machine that has no family matches every job.",
            "NEXT": ("A machine that has no family matches no job, but it comes second: a job that no idle machine "
                     "matches prefers a machine that has no family to a machine of another family."),
            "OTHER": "A machine that has no family matches no job, like a machine of another family.",
        }[p["blank"]]
        unchanged = ("which job of a queue starts, nor which job a job preempts" if spec.preempts() else
                     "which job of a queue starts")
        return ("In the dispatch step, a job that starts its operation on an idle machine prefers a machine that "
                "matches it (see Ticks). A machine matches a job when the family of the machine is the family of the "
                f"job (see Setups). {blank}\n\n"
                f"The preference only chooses the machine on which a job starts: it does not change {unchanged}. "
                "Whether the machine needs a setup follows the rules of Setups, as for any other start.")

    def machine_rules(self, spec, p):
        can = " that it can start on" if restricted(spec) else ""
        if spec.machine_pick == "IDLE":
            choice = "the one of {} that has been idle the longest, as defined below"
        else:
            choice = "the one of {} that comes first in machine order"
        rule = (f"When some of the idle machines of the station{can} match the job (see Setup-aware dispatch), it "
                f"starts on {choice.format('them')}.")
        if p["blank"] == "NEXT":
            rule += (f" When none of them matches the job but some of them have no family, it starts on "
                     f"{choice.format('those')}.")
        return [rule]
