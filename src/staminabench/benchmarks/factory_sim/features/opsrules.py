"""Operation-count rules (see engine/features/opsrules.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef
from staminabench.benchmarks.factory_sim.features.workrules import NO_EFFECT, ties

RULE_NAMES = {"FOPNR": "fewest operations remaining", "MOPNR": "most operations remaining"}


class OpsrulesDef(FeatureDef):
    NAME = "opsrules"
    TITLE = "Operations remaining"
    RULES = ("FOPNR", "MOPNR")
    ADDED = ("Two new dispatching rules, `FOPNR` and `MOPNR`, order the queues by the number of operations that their "
             "jobs have left, and `FOPNR` is now the dispatching rule")
    CROWDS = True

    def section(self, spec, p):
        inspection = (" A job that goes back to an operation after a failed inspection (see Inspection) is at the step "
                      "of that operation again, so it counts the operation steps from that step on."
                      if spec.has("inspection") else "")
        return ("The dispatching rules `FOPNR`, fewest operations remaining, and `MOPNR`, most operations remaining, "
                "order the queue of a station by the operations remaining of its jobs (see Dispatching rule). "
                f"{NO_EFFECT} The operations remaining of a job in a queue are the number of operation steps of its "
                "route from the "
                "step of its operation on, that step included; the steps that are not operations, such as W steps, do "
                f"not count.{inspection} The operations remaining are counted "
                "whenever the rule order of a queue is computed, with the route that the job has at that moment. For "
                "example, a job with the route `A2,W3,B4,C1` has 3 operations remaining in the queue of station A, 2 "
                "in the queue of station B and 1 in the queue of station C.")

    def rule_summary(self, spec, p, rule):
        return f"`{rule}`, {RULE_NAMES[rule]}"

    def rule_text(self, spec, p):
        fewest = "fewest" if spec.rule == "FOPNR" else "most"
        return (f"The dispatching rule is `{spec.rule}`, {RULE_NAMES[spec.rule]}. The rule order of a queue puts first "
                f"the jobs with the {fewest} operations remaining (see Operations remaining). {ties(spec)} The rule "
                "never preempts a job.")
