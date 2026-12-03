"""Hot lots (see engine/features/hotlots.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.srpt import more_ticks

VICTIMS = ("URGENCY", "TICKS")  # a hot job preempts the least urgent job that is not hot, or the one with most ticks left

VICTIM_TEXT = {
    "URGENCY": "the least urgent job that is not hot",
    "TICKS": "the job that is not hot with the most ticks left",
}


def held_out(spec, which: str) -> str:
    """The sentence of an order rule of this batch on the held jobs that stay in their queue, when hold is on."""
    if spec.has("hold") and spec.param("hold", "queued") == "STAY":
        return f" The held jobs stay out of the rule order, {which} (see Hold)."
    return ""


def rule_conditions(spec) -> str:
    """The sentence that the conditions of the dispatching rule in force, which preempts, do not limit the
    preemption by a hot job of a job that is not hot."""
    if spec.rule == "PRIORITY":
        cond = "its own condition for preempting, that the first job is more urgent than the job it preempts, is"
        why = ""
    elif spec.rule == "SRPT":
        cond = ("its own condition for preempting, that the job it preempts has at least "
                f"{more_ticks(spec.param('srpt', 'margin'))} left than the first job, is")
        why = ": the hot job preempts the job picked above whatever the ticks left of the two jobs"
    elif spec.rule == "EDD":
        cond = ("its own conditions for preempting, that the first job has an earlier due date than the job it "
                "preempts and that a job without a due date never preempts, are")
        why = (": the hot job preempts the job picked above whatever the due dates of the two jobs, also when the hot "
               "job has no due date")
    else:
        raise ValueError(f"no text for the preemption conditions of the rule {spec.rule}")
    return f"The dispatching rule does not decide this preemption, and {cond} not among these rules{why}."


class HotlotsDef(FeatureDef):
    NAME = "hotlots"
    TITLE = "Hot lots"
    ADDED = ("Jobs can now be hot lots, with the new key `hot` of RELEASE commands, and hot jobs come first in the "
             "rule order of every queue")

    def sample_params(self, spec, rnd):
        return {"preempt": rnd.random() < 0.6, "victim": rnd.choice(VICTIMS)}

    def param_changes(self, spec, p, rnd):
        if not p["preempt"]:
            return [ParamChange("preempt", True, "Hot jobs now preempt jobs that are not hot, under every rule")]
        new = "TICKS" if p["victim"] == "URGENCY" else "URGENCY"
        return [ParamChange("preempt", False, "Hot jobs no longer preempt jobs that are not hot"),
                ParamChange("victim", new, f"A hot job that preempts now preempts {VICTIM_TEXT[new]}, instead of "
                                           f"{VICTIM_TEXT[p['victim']]}")]

    def section(self, spec, p):
        made = ("A RELEASE command with the key `hot=1` creates a hot job, also called a hot lot. A job whose RELEASE "
                "command has no key `hot` is not hot. A job is hot or not from its creation on, and this never "
                "changes.")
        if spec.has("split"):
            made += " A child of an S step is hot when the job that took the step is hot (see Splitting)."
        if spec.has("replace"):
            made += " A replacement is not hot, whatever the job it replaces (see Replacement)."
        what = "the rule order of the queues and which jobs preempt which" if spec.preempts() else (
            "the rule order of the queues")
        return (f"{made}\n\nBeing hot changes only {what} (see Dispatching rule). It does not change the priority or "
                "the effective priority of a job, and the rules that read the urgency of jobs do not read whether "
                "they are hot.")

    def release_keys(self, spec, p):
        return [("hot=1", "The value of `hot` is always 1 (see Hot lots).")]

    def adds_preemption(self, spec, p):
        return p["preempt"]

    def order_rules(self, spec, p):
        rules = ["Hot lots change the rule order (see Hot lots): from the order that the paragraphs above give, the "
                 "hot jobs of the queue come first, in that order among themselves, and then the other jobs, in that "
                 "order among themselves." + held_out(spec, "hot or not")]
        if spec.preempts():
            rules.append("A job that is not hot never preempts a hot job: when the first job of the queue in rule "
                         "order is not hot, every rule that picks the job to preempt leaves out the hot jobs on "
                         "machines.")
        if p["preempt"]:
            if p["victim"] == "URGENCY":
                pick = ("the least urgent one, and among equally urgent ones, the one on the machine that comes last in "
                        "machine order")
            else:
                pick = ("the one with the most ticks left of its operation, and among those with as many ticks left, "
                        "the one on the machine that comes last in machine order")
            guarded = (", for example when every job that is not hot on a machine of the station is guarded (see "
                       "Preemption guard)" if spec.has("preemptguard") else "")
            none_left = f"When no job that is not hot is left after those rules{guarded}"
            if spec.rule_preempts():
                rest = (f"{rule_conditions(spec)} This preemption comes before that of the dispatching rule. "
                        f"{none_left}, the hot job preempts by the dispatching rule, with all its conditions, among the "
                        "hot jobs that are left.")
            else:
                rest = f"{none_left}, no job is preempted."
            rules.append(
                "Hot jobs preempt under every rule. In the dispatch step, when no job of the queue of a station can "
                "start and the first job of the queue in rule order is hot, it preempts a job that is not hot on a "
                f"machine of the station, even one that is more urgent than the hot job: among those jobs, {pick}. "
                "Every rule of this specification that keeps the first job from preempting some or all of the jobs "
                "on machines of its station, in this section or in another one, applies here too, and the job is "
                f"picked among the jobs that are left. {rest}")
        return rules

    def release_fields(self, gen, p, name, focus):
        if gen.chance(0.4 if focus else 0.2):
            return ["hot=1"]
        return []
