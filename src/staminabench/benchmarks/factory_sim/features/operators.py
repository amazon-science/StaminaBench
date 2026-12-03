"""Operators (see engine/features/operators.py)."""

from typing import Tuple

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.tooling import leaving_text
from staminabench.benchmarks.factory_sim.texts import and_list

MODES = ("LOAD", "WHOLE")
PICKS = ("LOWEST", "IDLE")
NUMBER_WORDS = {1: "one", 2: "two", 3: "three"}


def count_text(n: int) -> str:
    return "one operator" if n == 1 else f"{NUMBER_WORDS[n]} operators"


def steps_text(n: int) -> str:
    return "run step" if n == 1 else f"{n} run steps"


def stay_text(p) -> str:
    if p["mode"] == "WHOLE":
        return "for its whole operation"
    return f"for the first {steps_text(p['load'])} in which it is processed"


def modes(count: int) -> Tuple[str, ...]:
    """The modes that can go with `count` operators. One operator that stays for the whole operation would let only
    one job be on a machine at a time in the whole factory: a job whose tool is held could never start anyway, so that
    the blocked rule of Tooling would never decide anything. That combination is never used."""
    return MODES if count > 1 else ("LOAD",)


def pick_text(pick: str) -> str:
    if pick == "LOWEST":
        return "the free operator with the lowest number"
    return "the operator that has been free the longest"


def unprocessed_run_steps(spec) -> list:
    """The kinds of run steps in which a job is on its machine but is not processed, by the features of `spec`, as
    phrases in which `its` is the job."""
    return [phrase for phrase, on in (
        ("a run step in which its machine is set up for it (see Setups)", spec.has("setups")),
        ("a run step in which its machine is down (see Breakdowns)",
         spec.has("breakdowns") and spec.param("breakdowns", "mode") == "STAY"),
        ("a run step of a break tick (see Shifts)", spec.has("shifts") and spec.param("shifts", "mode") == "STOP"),
        ("a run step in which its machine warms up (see Warmup)", spec.has("warmup"))) if on]


class OperatorsDef(FeatureDef):
    NAME = "operators"
    TITLE = "Operators"
    ADDED = "A job now needs one of a pool of operators shared by all stations to start an operation"
    RESTRICTS_MACHINES = True

    def sample_params(self, spec, rnd):
        count = rnd.randint(1, 3)
        return {"count": count, "mode": rnd.choice(modes(count)), "load": rnd.randint(1, 2),
                "pick": rnd.choice(PICKS)}

    def param_changes(self, spec, p, rnd):
        count = rnd.choice([n for n in (1, 2, 3) if n != p["count"] and p["mode"] in modes(n)])
        mode = "WHOLE" if p["mode"] == "LOAD" else "LOAD"
        pick = "IDLE" if p["pick"] == "LOWEST" else "LOWEST"
        changes = [
            ParamChange("count", count, f"The factory now has {count_text(count)} instead of "
                                        f"{count_text(p['count'])}"),
            ParamChange("pick", pick, f"A job that starts now takes {pick_text(pick)}, instead of "
                                      f"{pick_text(p['pick'])}"),
        ]
        if mode in modes(p["count"]):
            changes.insert(1, ParamChange("mode", mode, f"An operator now stays with a job "
                                                        f"{stay_text(dict(p, mode=mode))}, instead of {stay_text(p)}"))
        if p["mode"] == "LOAD":
            load = 2 if p["load"] == 1 else 1
            changes.append(ParamChange("load", load, f"An operator now stays with a job "
                                                     f"{stay_text(dict(p, load=load))}, instead of {stay_text(p)}"))
        return changes

    def section(self, spec, p):
        n = p["count"]
        numbers = and_list([str(k) for k in range(1, n + 1)])
        named = f"numbered {numbers}" if n > 1 else "numbered 1"
        if p["pick"] == "LOWEST":
            pick = ("A job that starts its operation takes, at its `START` event, the free operator with the lowest "
                    "number.")
        else:
            pick = ("A job that starts its operation takes, at its `START` event, the free operator that has been free "
                    "the longest. That is the one that became free at the earliest tick, an operator that has never "
                    "been with a job counting as free since tick 0, and among operators free since the same tick, the "
                    "one with the lowest number.")
        if p["mode"] == "WHOLE":
            stay = "The operator stays with the job until the job leaves the machine."
        else:
            load = p["load"]
            nth = {1: "the first", 2: "the second"}[load]
            skipped = unprocessed_run_steps(spec)
            unprocessed = (" A run step in which the job is on its machine but is not processed, so that its work time "
                           f"does not grow, such as {and_list(skipped, 'or')}, does not count, and the operator stays "
                           "with the job during it." if skipped else "")
            stay = (f"The operator stays with the job for the first {steps_text(load)} after its `START` in which the "
                    "machine processes the job, that is, in which the work time of the job grows. At the end of the "
                    f"run step of tick t that is {nth} of them, the operator becomes free again, at tick t."
                    + unprocessed)
        text = (f"The factory has {count_text(n)}, {named}, shared by all stations. An operator is free or with a "
                "job. At tick 0 every operator is free.\n\n"
                "A job can start its operation on a machine only when an operator is free: while no operator is "
                "free, no job can start at any station. Whether an operator is free plays no part in whether a "
                "machine counts as idle in the dispatch step (see Ticks): while no operator is free, a machine that "
                "holds no job counts as idle as it would while an operator is free, but no job starts on it. "
                f"{pick} The dispatch step serves the stations in the order "
                "of their letters and starts one job after another (see Ticks), so that the jobs that start first "
                f"take the free operators.\n\n{stay} When the job leaves the machine while the operator is with it, "
                f"{leaving_text(spec)}, the operator becomes free again at once, as the job leaves.")
        if spec.preempts():
            text += ("\n\nA job that preempts another one starts its operation, so it needs an operator too. While "
                     "an operator is free, the operators do not limit preemption. While no operator is free, the first "
                     "job of a queue can preempt only a job on a machine that has an operator with it: the rule of "
                     "preemption (see Dispatching rule) leaves out the jobs on machines of the station that have no "
                     "operator with them. The operator of the preempted job becomes free as that job leaves the "
                     "machine, and the preempting job then takes an operator at its `START` by the rule above.")
        return text

    def step_notes(self, spec, p):
        if p["mode"] == "LOAD":
            return {"RUN": ["At the end of this step, some operators become free (see Operators)."]}
        return {}

    def report_lines(self, spec, p):
        return ["A line per operator, in ascending order of number: `OPERATOR <k> <starts> <ticks>`, where starts is "
                "the number of `START` events at which a job took the operator and ticks is the number of run steps "
                "during which it was with a job."]
