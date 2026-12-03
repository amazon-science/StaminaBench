"""Progress (see engine/features/progress.py)."""

from staminabench.benchmarks.factory_sim.features.aging import levels_text, raised_by
from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange

COUNTS = ("OPERATIONS", "STATIONS")
PERS = (1, 2, 3)
CAPS = (1, 2, 3, 4)


def count_text(count: str) -> str:
    if count == "OPERATIONS":
        return "the number of operations it has ended"
    return "the number of different stations at which it has ended an operation"


def per_text(per: int) -> str:
    return "one level per unit of progress" if per == 1 else f"one level per {per} units of progress"


class ProgressDef(FeatureDef):
    NAME = "progress"
    TITLE = "Progress"
    ADDED = "The progress of a job along its route now raises its effective priority"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"per": rnd.choice(PERS), "cap": rnd.choice(CAPS[:-1]), "count": rnd.choice(COUNTS)}

    def param_changes(self, spec, p, rnd):
        count = "STATIONS" if p["count"] == "OPERATIONS" else "OPERATIONS"
        per = rnd.choice([v for v in PERS if abs(v - p["per"]) == 1])
        cap = rnd.choice([v for v in CAPS if abs(v - p["cap"]) == 1])
        return [ParamChange("count", count, f"The progress of a job is now {count_text(count)}, instead of "
                                            f"{count_text(p['count'])}"),
                ParamChange("per", per, f"Progress now raises the effective priority by {per_text(per)}, instead of "
                                        f"{per_text(p['per'])}"),
                ParamChange("cap", cap, f"Progress now raises the effective priority by at most {levels_text(cap)}, "
                                        f"instead of {levels_text(p['cap'])}")]

    def section(self, spec, p):
        if p["count"] == "OPERATIONS":
            count = ("Every job has a progress: the number of operations it has ended, that is, the number of its "
                     "`FINISH` events. At each `FINISH` event of a job, its progress grows by 1, right after the "
                     "event, before the job goes on with its route.")
            if spec.has("inspection"):
                count += (" Every `FINISH` counts, also that of an operation that the job takes again after a failed "
                          "inspection (see Inspection).")
        else:
            count = ("Every job has a progress: the number of different stations at which it has ended an "
                     "operation, with a `FINISH` event on a machine of that station. At a `FINISH` event of a job on "
                     "a machine of a station at which the job has not ended an operation before, its progress grows "
                     "by 1, right after the event, before the job goes on with its route. At a `FINISH` event on a "
                     "machine of a station at which it has ended an operation before, its progress stays as it is.")
        new = "A job has the progress 0 when it is created"
        if spec.has("split"):
            if p["count"] == "OPERATIONS":
                new += (", except a child of an S step (see Splitting), which starts with the progress that its job "
                        "has at the S step")
            else:
                new += (", except a child of an S step (see Splitting), which starts with the progress that its job "
                        "has at the S step: the stations at which its job ended operations before the S step count as "
                        "stations at which the child has ended an operation")
        parts = [count, new + ". Nothing else changes the progress of a job."]
        if spec.has("outsourcing"):
            parts.append("An outsourced operation ends without a `FINISH` event (see Outsourcing), so it does not "
                         "change the progress.")
        if spec.has("join"):
            parts.append("When a split joins (see Joining), the lot that goes on keeps its own progress.")
        if spec.has("replace"):
            parts.append("A replacement (see Replacement) starts with the progress 0.")
        return (" ".join(parts) + "\n\nThe progress raises the effective priority of the job (see Jobs), in every "
                "state.")

    def priority_rule(self, spec, p):
        return (f"Progress: the effective priority of a job is {raised_by('d', p['per'], p['cap'])}, where d is the "
                "progress of the job (see Progress).")
