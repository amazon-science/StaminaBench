"""The rule CYCLE, which serves the families of jobs in turn at each station (see engine/features/cycle.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.wspt import rule_section

MODES = ("EACH", "EXHAUST")
WITHIN = ("QUEUE", "SPT", "PRIORITY")


def mode_summary(mode: str) -> str:
    if mode == "EACH":
        return "those of the family that follows the last family of the station"
    return "those of the last family of the station itself"


def within_summary(within: str) -> str:
    return {"QUEUE": "by the tie-break of the rules alone", "SPT": "with the fewest ticks left first",
            "PRIORITY": "with the more urgent first"}[within]


class CycleDef(FeatureDef):
    NAME = "cycle"
    TITLE = "Family cycle"
    REQUIRES = ("setups",)
    RULES = ("CYCLE",)
    ADDED = ("A new dispatching rule, `CYCLE`, which serves the families of jobs in turn at each station, is added and "
             "is now in force")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES), "within": rnd.choice(WITHIN)}

    def param_changes(self, spec, p, rnd):
        if spec.rule != "CYCLE":
            return []
        mode = "EXHAUST" if p["mode"] == "EACH" else "EACH"
        within = rnd.choice([w for w in WITHIN if w != p["within"]])
        return [ParamChange("mode", mode, f"Under the `CYCLE` rule, the jobs that come first at a station are now "
                                          f"{mode_summary(mode)}, instead of {mode_summary(p['mode'])}"),
                ParamChange("within", within, f"Under the `CYCLE` rule, the jobs of one family now come "
                                              f"{within_summary(within)}, instead of {within_summary(p['within'])}")]

    def section(self, spec, p):
        return rule_section("`CYCLE`, family cycle,")

    def rule_text(self, spec, p):
        from staminabench.benchmarks.factory_sim.describe import ties_text
        if p["mode"] == "EACH":
            order = ("The rule order of a queue puts first the jobs of the family that follows the last family of the "
                     "station, then the jobs of the family that follows that one, and last the jobs of the last "
                     "family itself. So after a job of family 1 starts at a station, the jobs of family 2 come first "
                     "there, then those of family 3, then those of family 1.")
        else:
            order = ("The rule order of a queue puts first the jobs of the last family of the station, then the jobs "
                     "of the family that follows it, and last the jobs of the family that follows that one. So after "
                     "a job of family 1 starts at a station, the jobs of family 1 come first there, then those of "
                     "family 2, then those of family 3.")
        within = {
            "QUEUE": "The rule ranks the jobs of one family equal.",
            "SPT": "Among the jobs of one family, the rule puts first the jobs with the fewest ticks left of their "
                   "operation (see Routes).",
            "PRIORITY": "Among the jobs of one family, the rule puts the more urgent jobs first (see Jobs).",
        }[p["within"]]
        return "\n\n".join([
            "The dispatching rule is `CYCLE`, family cycle: each station serves the families of the jobs (see "
            "Setups) in turn. The last family of a station is the family of the job of the last `START` event at "
            "that station, on any of its machines. A station at which no job has started yet has no last family. "
            "The last family belongs to the station, apart from the families of its machines (see Setups): nothing "
            "but a `START` event at the station changes it. "
            "The families follow each other in a cycle: family 2 follows family 1, family 3 follows family 2, and "
            "family 1 follows family 3.",
            order + " At a station that has no last family, the rule order puts first the jobs of family 1, then "
            "those of family 2, then those of family 3. " + within + " " + ties_text(spec),
            "The last family of a station changes at every `START` event at the station, also in the middle of a "
            "dispatch step: when a station starts several jobs in one dispatch step, the rule order for each start "
            "after the first one follows the family of the job that started just before it. The rule never preempts "
            "a job.",
        ])

    def rule_summary(self, spec, p, rule):
        return "`CYCLE`, family cycle"

    def preempts(self, spec):
        return False
