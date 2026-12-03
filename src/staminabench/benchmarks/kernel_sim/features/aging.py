"""Aging (see engine/features/aging.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange

PERIODS = range(1, 6)
CAPS = range(1, 5)


def levels_text(n: int) -> str:
    return "1 level" if n == 1 else f"{n} levels"


class AgingDef(FeatureDef):
    NAME = "aging"
    TITLE = "Aging"
    ADDED = "Processes now age while they wait in the ready queue, and their age raises their effective priority"

    def sample_params(self, spec, rnd):
        return {"period": rnd.choice(PERIODS[:-1]), "cap": rnd.choice(CAPS[:-1])}

    def param_changes(self, spec, p, rnd):
        period = rnd.choice([v for v in PERIODS if abs(v - p["period"]) == 1])
        cap = rnd.choice([v for v in CAPS if abs(v - p["cap"]) == 1])
        return [ParamChange("period", period, f"Aging now raises the effective priority by one level per {period} "
                                              f"ticks of age, instead of per {p['period']} ticks"),
                ParamChange("cap", cap, f"Aging now raises the effective priority by at most {levels_text(cap)}, "
                                        f"instead of {levels_text(p['cap'])}")]

    def section(self, spec, p):
        from staminabench.benchmarks.kernel_sim.describe import and_list
        ways = (["expires"] if spec.sliced() else []) + (["is preempted"] if spec.preempts() else []) + ["blocks"]
        unseen = (["stopped"] if spec.has("stop") else []) + (["throttled"] if spec.has("quota") else [])
        return ("Every process has an age, a number of ticks. A process has age 0 when it is created. In the run "
                "step, once the ready times have grown, the age of every process in the ready queue grows by 1. A "
                "process keeps its age when it is dispatched and while it runs. Its age goes back to 0 when it "
                f"leaves its CPU, for whatever reason: when it {and_list(ways, 'or')}, for example. A process "
                "that leaves the ready queue without having been on a CPU keeps its age" + (
                    f", for example when it is {' or '.join(unseen)} while `READY`" if unseen else "") + ". Nothing else changes the age. The age raises the effective priority of the process (see Processes).")

    def priority_rule(self, spec, p):
        return (f"Aging raises it by ⌊a / {p['period']}⌋ levels, where a is the age of the process (see Aging), but "
                f"by at most {levels_text(p['cap'])}.")

    def step_notes(self, spec, p):
        return {"RUN": ["Then the processes in the ready queue age (see Aging)."]}
