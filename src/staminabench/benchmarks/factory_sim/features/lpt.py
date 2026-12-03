"""The rule LPT, longest processing time (see engine/features/lpt.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef
from staminabench.benchmarks.factory_sim.features.wspt import TIES, rule_section, ties_change, urgent_ties_text


class LptDef(FeatureDef):
    NAME = "lpt"
    TITLE = "Longest processing time"
    RULES = ("LPT",)
    ADDED = "A new dispatching rule, `LPT`, longest processing time, is added and is now in force"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"ties": rnd.choice(TIES)}

    def param_changes(self, spec, p, rnd):
        if spec.rule != "LPT":
            return []
        return [ties_change("LPT", p, "equally many ticks left")]

    def section(self, spec, p):
        return rule_section("`LPT`, longest processing time,")

    def rule_text(self, spec, p):
        from staminabench.benchmarks.factory_sim.describe import ties_text
        return ("The dispatching rule is `LPT`, longest processing time. The rule order of a queue puts first the "
                "jobs with the most ticks left of their operation (see Routes)."
                + urgent_ties_text(p, "equally many ticks left") + " " + ties_text(spec)
                + " The rule never preempts a job.")

    def rule_summary(self, spec, p, rule):
        return "`LPT`, longest processing time"

    def preempts(self, spec):
        return False
