"""Slack (see engine/features/slack.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef
from staminabench.benchmarks.factory_sim.features.workrules import no_effect_text, ties, work_text


class SlackDef(FeatureDef):
    NAME = "slack"
    TITLE = "Slack"
    REQUIRES = ("duedates",)
    RULES = ("SLACK",)
    ADDED = ("A new dispatching rule, `SLACK`, puts first the jobs whose due dates leave the least slack, and `SLACK` is "
             "now the dispatching rule")
    CROWDS = True

    def section(self, spec, p):
        return "\n\n".join([
            "The dispatching rule `SLACK`, least slack, orders the queue of a station by the slack of its jobs (see "
            f"Dispatching rule). {no_effect_text(spec, self.TITLE)} The slack of a job that is in a queue and has a "
            "due date (see Due dates) is d − t − w, "
            "where d is its due date, t is the current tick and w is its work remaining. The slack is computed "
            "whenever the rule order of a queue is computed, and it can be zero or negative. A job without a due date "
            "has no slack. For example, at tick 10, a job with the due date 20 and the work remaining 7 has the slack "
            "3, and a job with the due date 12 and the work remaining 5 has the slack −3.",
            work_text(spec, self.TITLE)])

    def rule_summary(self, spec, p, rule):
        return "`SLACK`, least slack"

    def rule_text(self, spec, p):
        return ("The dispatching rule is `SLACK`, least slack. The rule order of a queue puts first the jobs that have "
                "a due date, those with the smallest slack first (see Slack), and then the jobs without a due date, "
                f"which the rule ranks equal. {ties(spec)} The rule never preempts a job.")
