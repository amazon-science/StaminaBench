"""Aging (see engine/features/aging.py)."""

from staminabench.benchmarks.factory_sim.engine.core_names import FEATURE_TERMINALS
from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list, quoted, ticks_text

RESETS = ("MACHINE", "NEVER")
AGES = ("QUEUED", "WAITING")
PERIODS = (2, 3, 4, 5)
CAPS = (1, 2, 3, 4)


def levels_text(n: int) -> str:
    return "1 level" if n == 1 else f"{n} levels"


def raised_by(base: str, per: int, cap: int) -> str:
    """`raised by ⌊x / per⌋ levels, but by at most cap levels`, for the quantity `base`, such as `a`."""
    levels = f"{base} levels" if per == 1 else f"⌊{base} / {per}⌋ levels"
    return f"raised by {levels}, but by at most {levels_text(cap)}"


class AgingDef(FeatureDef):
    NAME = "aging"
    TITLE = "Aging"
    ADDED = "Jobs now age while they wait, and their age raises their effective priority"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"period": rnd.choice(PERIODS[:-1]), "cap": rnd.choice(CAPS[:-1]), "reset": rnd.choice(RESETS),
                "ages": rnd.choice(AGES)}

    def param_changes(self, spec, p, rnd):
        if p["reset"] == "MACHINE":
            reset = ParamChange("reset", "NEVER", "The age of a job now never goes back to 0, instead of going back "
                                                  "to 0 whenever the job leaves a machine")
        else:
            reset = ParamChange("reset", "MACHINE", "The age of a job now goes back to 0 whenever the job leaves a "
                                                    "machine, instead of never")
        if p["ages"] == "QUEUED":
            ages = ParamChange("ages", "WAITING", "Jobs now age also while they wait, not only while they are in a "
                                                  "queue")
        else:
            ages = ParamChange("ages", "QUEUED", "Jobs now age only while they are in a queue, no longer while they "
                                                 "wait")
        period = rnd.choice([v for v in PERIODS if abs(v - p["period"]) == 1])
        cap = rnd.choice([v for v in CAPS if abs(v - p["cap"]) == 1])
        return [reset, ages,
                ParamChange("period", period, f"Aging now raises the effective priority by one level per "
                                              f"{ticks_text(period)} of age, instead of per "
                                              f"{ticks_text(p['period'])}"),
                ParamChange("cap", cap, f"Aging now raises the effective priority by at most {levels_text(cap)}, "
                                        f"instead of {levels_text(p['cap'])}")]

    def section(self, spec, p):
        from staminabench.benchmarks.factory_sim.features import active  # the registry imports this module
        if p["ages"] == "QUEUED":
            grow = ("Every job has an age, a number of ticks, 0 when it is created. In the run step of every tick "
                    "(see Ticks), every job in the state `QUEUED`, that is every job in a queue, ages: its age grows "
                    "by 1.")
            others = ["BUSY", "WAITING"]
        else:
            grow = ("Every job has an age, a number of ticks, 0 when it is created. In the run step of every tick "
                    "(see Ticks), every job in the state `QUEUED` or `WAITING` ages: its age grows by 1. So a job "
                    "ages while it is in a queue and while it waits, for any reason.")
            others = ["BUSY"]
        for state in [s for d, q in active(spec) for s, _ in d.states(spec, q)]:
            if state not in FEATURE_TERMINALS and state not in others:
                others.append(state)
        grow += f" A job in any other state, such as {and_list(quoted(others), 'or')}, does not age."
        hold = spec.params("hold")
        if hold and hold["queued"] == "STAY":
            grow += " A held job that stays in its queue (see Hold) is in the state `QUEUED`, so it ages."
        if p["reset"] == "MACHINE":
            ways = "when it ends its operation" + (" or when it is preempted" if spec.preempts() else "")
            reset = ("The age of a job goes back to 0 whenever the job leaves a machine, for any reason, such as "
                     f"{ways}, at the moment it leaves. Nothing else changes the age. A job keeps "
                     "its age when it starts an operation and while it is on a machine, where it does not age: so a "
                     "job on a machine has the age it had when it started, until it leaves the machine.")
        else:
            reset = "The age of a job never goes back to 0: a job keeps its age in every state."
            if p["ages"] == "QUEUED":
                reset += (" So the age of a job is the number of run steps in which it was in a queue, which is its "
                          "queue time (see Report).")
        return (f"{grow} {reset}\n\n"
                "The age raises the effective priority of the job (see Jobs), in every state.")

    def priority_rule(self, spec, p):
        return (f"Aging: the effective priority of a job is {raised_by('a', p['period'], p['cap'])}, where a is the "
                "age of the job (see Aging).")

    def step_notes(self, spec, p):
        states = "in a queue" if p["ages"] == "QUEUED" else "in a queue or waiting"
        return {"RUN": [f"In this step, every job {states} also ages by 1 (see Aging)."]}
