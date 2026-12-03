"""Critical ratio (see engine/features/critratio.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef
from staminabench.benchmarks.factory_sim.features.workrules import no_effect_text, ties, work_text


class CritratioDef(FeatureDef):
    NAME = "critratio"
    TITLE = "Critical ratio"
    REQUIRES = ("duedates",)
    RULES = ("CR",)
    ADDED = ("A new dispatching rule, `CR`, critical ratio, puts first the jobs whose time until their due date is the "
             "smallest compared with their work remaining, and `CR` is now the dispatching rule")
    CROWDS = True

    def section(self, spec, p):
        return "\n\n".join([
            "The dispatching rule `CR`, critical ratio, orders the queue of a station by the critical ratio of its "
            f"jobs (see Dispatching rule). {no_effect_text(spec, self.TITLE)} The critical ratio of a job that is in "
            "a queue and has a due date (see Due "
            "dates) is the fraction (d − t) / w, where d is its due date, t is the current tick and w is its work "
            "remaining. As a job in a queue has at least 1 tick left of its operation, w is at least 1. The critical "
            "ratio is computed whenever the rule order of a queue is computed. It is zero when the due date is the "
            "current tick and negative when the due date has passed. A job without a due date has no critical ratio.",
            "The simulator compares two critical ratios exactly, with integers and without division: the ratio "
            "(d1 − t) / w1 is smaller than the ratio (d2 − t) / w2 when (d1 − t) × w2 < (d2 − t) × w1, and the two "
            "are equal when (d1 − t) × w2 = (d2 − t) × w1. For example, at tick 10, a job with the due date 16 and "
            "the work remaining 4 has the ratio 6 / 4, and a job with the due date 13 and the work remaining 2 has "
            "the ratio 3 / 2: the two are equal, as 6 × 2 = 3 × 4. Of two jobs with the due date 8 at tick 10, the "
            "one with the work remaining 1 has the ratio (−2) / 1 and the one with the work remaining 4 the ratio "
            "(−2) / 4, and the first one is smaller, as (−2) × 4 < (−2) × 1.",
            work_text(spec, self.TITLE),
        ])

    def rule_summary(self, spec, p, rule):
        return "`CR`, critical ratio"

    def rule_text(self, spec, p):
        return ("The dispatching rule is `CR`, critical ratio. The rule order of a queue puts first the jobs that have "
                "a due date, those with the smallest critical ratio first (see Critical ratio), and then the jobs "
                f"without a due date, which the rule ranks equal. {ties(spec)} The rule never preempts a job.")
