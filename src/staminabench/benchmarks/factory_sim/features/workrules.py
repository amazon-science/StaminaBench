"""Work rules (see engine/features/workrules.py). The work remaining of a job is also read by the rules of slack and
critratio: the first of these sections that is on defines it, and the others refer to it."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef
from staminabench.benchmarks.factory_sim.texts import and_list

WORK_FEATURES = ("slack", "critratio", "workrules")  # in registry order
RULE_NAMES = {"MWKR": "most work remaining", "LWKR": "least work remaining"}
NO_EFFECT = "While another rule is in force, this section has no effect."


def ties(spec) -> str:
    """The tie-break sentence of the rules (describe.ties_text)."""
    from staminabench.benchmarks.factory_sim.describe import ties_text  # describe imports this module
    return ties_text(spec)


def work_home(spec) -> str:
    """The title of the section that defines the work remaining: the first of WORK_FEATURES that is on."""
    from staminabench.benchmarks.factory_sim.features import BY_NAME
    return next(BY_NAME[name].TITLE for name in WORK_FEATURES if spec.has(name))


def work_definition(spec) -> str:
    """The definition of the work remaining, for the section of the first of WORK_FEATURES that is on."""
    if spec.has("lotsize"):
        later = ("A later operation counts with all the ticks of that operation for the quantity that the job has at "
                 "that moment, as when a job moves to the station of an operation (see Lot sizes).")
    else:
        later = "A later operation `<station><n>` counts with n ticks."
    notes = []
    if spec.has("alternates") and spec.param("alternates", "extra"):
        notes.append("The extra tick of an operation at an alternate (see Alternates) is part of the ticks left of the "
                     "operation of a job that moved to the alternate; a later operation counts without it, as the job "
                     "has not moved to its station yet.")
    if spec.has("inspection"):
        notes.append("A job that goes back to an operation after a failed inspection (see Inspection) is at the step "
                     "of that operation again: its later operations are the operation steps that come after that "
                     "step.")
    quantity = " of quantity 1" if spec.has("lotsize") else ""
    return " ".join([
        "The work remaining of a job in a queue is the number of ticks left of its operation (see Routes) plus the "
        "ticks of each of its later operations. The later operations of the job are the operation steps of its route "
        "that come after the step of its operation, whatever steps come between them; the steps that are not "
        "operations, such as W steps, add nothing.", later] + notes + [
        "The work remaining is computed whenever the rule order of a queue is computed, with the ticks left and the "
        f"route that the job has at that moment. For example, a job{quantity} with the route `A2,W3,B4,C1` that is in "
        "the queue of station A with 2 ticks left of its operation has the work remaining 2 + 4 + 1 = 7, and in the "
        "queue of station B with 4 ticks left, it has the work remaining 4 + 1 = 5."])


def no_effect_text(spec, title: str) -> str:
    """The sentence of the section `title` of WORK_FEATURES on the time while another rule is in force, when it has no
    effect, except for the work remaining that it defines when it is the section that defines it."""
    from staminabench.benchmarks.factory_sim.features import BY_NAME
    readers = [BY_NAME[name].TITLE for name in WORK_FEATURES if spec.has(name) and BY_NAME[name].TITLE != title]
    if work_home(spec) != title or not readers:
        return NO_EFFECT
    sections = f"the section {readers[0]}" if len(readers) == 1 else f"the sections {and_list(readers)}"
    return (f"While another rule is in force, this section has no effect, except that the rules of {sections} also "
            "read the work remaining that it defines.")


def work_text(spec, title: str) -> str:
    """The definition of the work remaining for the section `title` when it is the one that defines it, else a
    reference to that section."""
    home = work_home(spec)
    if home == title:
        return work_definition(spec)
    return f"The work remaining of a job in a queue is defined in the section {home}."


class WorkrulesDef(FeatureDef):
    NAME = "workrules"
    TITLE = "Work remaining"
    RULES = ("MWKR", "LWKR")
    ADDED = ("Two new dispatching rules, `MWKR` and `LWKR`, order the queues by the work remaining of their jobs, and "
             "`MWKR` is now the dispatching rule")
    CROWDS = True

    def section(self, spec, p):
        return ("The dispatching rules `MWKR`, most work remaining, and `LWKR`, least work remaining, order the queue of "
                "a station by the work remaining of its jobs (see Dispatching rule). "
                f"{no_effect_text(spec, self.TITLE)}\n\n" + work_text(spec, self.TITLE))

    def rule_summary(self, spec, p, rule):
        return f"`{rule}`, {RULE_NAMES[rule]}"

    def rule_text(self, spec, p):
        most = "most" if spec.rule == "MWKR" else "least"
        return (f"The dispatching rule is `{spec.rule}`, {RULE_NAMES[spec.rule]}. The rule order of a queue puts first "
                f"the jobs with the {most} work remaining (see {work_home(spec)}). {ties(spec)} The rule never "
                "preempts a job.")
