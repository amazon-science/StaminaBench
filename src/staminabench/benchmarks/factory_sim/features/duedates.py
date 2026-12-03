"""Due dates and the rule EDD (see engine/features/duedates.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange

TIES = ("QUEUE", "URGENT")
# The feature tags whose workloads in focus give a due date to almost every job.
DUE_FOCUS = ("duedates", "lateboost", "slack", "critratio")


def urgent_ties(p) -> str:
    if p["ties"] != "URGENT":
        return ""
    return (" Among jobs with the same due date, and among jobs without a due date, the rule puts the more urgent "
            "ones first (see Jobs).")


class DuedatesDef(FeatureDef):
    NAME = "duedates"
    TITLE = "Due dates"
    RULES = ("EDD",)
    ADDED = ("Jobs now have due dates, given by the new key `due` of RELEASE commands, and a new dispatching rule, "
             "`EDD`, earliest due date, is added and is now in force")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"preempt": rnd.random() < 0.5, "ties": rnd.choice(TIES)}

    def param_changes(self, spec, p, rnd):
        if spec.rule != "EDD":
            return []
        preempt = ("The `EDD` rule no longer preempts jobs" if p["preempt"] else "The `EDD` rule now preempts jobs")
        if p["ties"] == "QUEUE":
            ties = ParamChange("ties", "URGENT", "Under the `EDD` rule, of two jobs with the same due date the more "
                                                 "urgent one now comes first")
        else:
            ties = ParamChange("ties", "QUEUE", "Under the `EDD` rule, jobs with the same due date now come by the "
                                                "tie-break of the rules alone, whatever their urgency")
        return [ParamChange("preempt", not p["preempt"], preempt), ties]

    def section(self, spec, p):
        due = ("A job has a due date, a tick, when its RELEASE command has the key `due`: the value of that key. A "
               "job whose RELEASE command has no key `due` has no due date.")
        if spec.has("split"):
            due += (" A child of an S step (see Splitting) gets the due date of its job, or no due date when its job "
                    "has none.")
        if spec.has("replace"):
            due += " A replacement (see Replacement) has no due date."
        due += " The due date of a job never changes."
        tardiness = ("The tardiness of a job that has terminated and has a due date d is f − d, where f is its finish "
                     "tick, when f is later than d, and 0 otherwise. A job that has not terminated at the end, or "
                     "that has no due date, has no tardiness (see Report).")
        rule = ("This section also adds the dispatching rule `EDD`, earliest due date, to the rules that the "
                "specification can put in force. While it is in force, the Dispatching rule section gives its rules. "
                "While another rule is in force, the rule `EDD` plays no part, but the due dates and the tardiness "
                "still do.")
        return "\n\n".join([due, tardiness, rule])

    def rule_text(self, spec, p):
        # describe imports the features
        from staminabench.benchmarks.factory_sim.describe import preemption_text, ties_text
        order = ("The dispatching rule is `EDD`, earliest due date. The rule order of a queue puts first the jobs "
                 "with the earliest due date (see Due dates), and the jobs without a due date after every job that "
                 "has one." + urgent_ties(p) + " " + ties_text(spec))
        if not p["preempt"]:
            return order + " The rule never preempts a job."
        return (order + "\n\n"
                "The rule preempts. In the dispatch step, when no job of the queue of a station can start, the first "
                "job of the queue in rule order preempts the job with the latest due date on a machine of that "
                "station, if the first job has an earlier due date than that job (see Ticks). A job without a due "
                "date counts as due later than every job that has one: so a job with a due date can preempt a job "
                "without one, and a job without a due date never preempts. Among jobs on machines with the same "
                "latest due date, or without due dates, it preempts the one on the machine that comes last in machine "
                "order, whatever their urgency. " + preemption_text(spec))

    def rule_summary(self, spec, p, rule):
        return "`EDD`, earliest due date"

    def preempts(self, spec):
        return spec.rule == "EDD" and spec.param(self.NAME, "preempt")

    def release_keys(self, spec, p):
        return [("due=<tick>", "The value of `due` is a tick, not smaller than the `at` of the command.")]

    def job_fields(self, spec, p):
        return ["tardiness is the tardiness of the job, or `-` when it has none (see Due dates)"]

    def release_fields(self, gen, p, name, focus):
        """A due date after the release tick by the ticks of the operations of the route and a margin, so that some
        jobs end late and some in time."""
        tick, last, _, route = gen.releases[-1]  # the release of `name`, which the generator has just added
        assert last == name
        if not gen.chance(0.95 if any(gen.focused(tag) for tag in DUE_FOCUS) else 0.75):
            return []
        work = sum(int(token[1:]) for token in route if gen.is_operation(token))
        return [f"due={max(tick, tick + work + gen.rnd.randint(-2, 12))}"]
