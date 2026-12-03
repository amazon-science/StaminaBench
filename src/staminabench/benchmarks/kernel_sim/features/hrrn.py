"""The policy HRRN (see engine/features/hrrn.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.iocost import reload_text
from staminabench.benchmarks.kernel_sim.features.speed import ticks_off_text

WAITS = ("LAST", "TOTAL")


def ticks_text(n: int) -> str:
    return "1 tick" if n == 1 else f"{n} ticks"


def wait_text(wait: str) -> str:
    """What the waiting time w of a ready process counts, for the summary of a change."""
    if wait == "LAST":
        return "the ticks it has waited in the ready queue since it last entered it"
    return "its ready time"


class HrrnDef(FeatureDef):
    NAME = "hrrn"
    TITLE = "Highest response ratio next"
    POLICIES = ("HRRN",)
    ADDED = ("A new scheduling policy, `HRRN`, highest response ratio next, is added and is now in force")

    def sample_params(self, spec, rnd):
        return {"slices": rnd.random() < 0.5, "wait": rnd.choice(WAITS)}

    def param_changes(self, spec, p, rnd):
        if spec.policy != "HRRN":
            return []
        wait = "TOTAL" if p["wait"] == "LAST" else "LAST"
        slices = ("Under the `HRRN` policy, processes no longer have time slices" if p["slices"] else
                  "Under the `HRRN` policy, processes now have time slices")
        return [ParamChange("slices", not p["slices"], slices),
                ParamChange("wait", wait, f"Under the `HRRN` policy, the waiting time of a process now counts "
                                          f"{wait_text(wait)}, instead of {wait_text(p['wait'])}")]

    def section(self, spec, p):
        if p["wait"] == "LAST":
            wait = ("w is the number of ticks it has waited in the ready queue since it last entered it: in the steps "
                    "of tick t, a process that last entered the ready queue at tick e has w = t − e, so that a "
                    "process that entered the ready queue in tick t has w = 0. Every time a process enters the ready "
                    "queue, w starts again from 0.")
            if spec.has("renice"):
                wait += (" A RENICE command that moves a `READY` process within the ready queue does not make it "
                         "enter the ready queue again (see Priority changes), so that its w goes on.")
        else:
            wait = ("w is its ready time at that moment: the number of run steps in which it waited in the ready "
                    "queue since it was created, the ready field of its PROC line (see Report). In the steps of tick "
                    "t, this counts the run steps of the ticks before t.")
        return ("When the scheduling policy is `HRRN`, every process in the ready queue has a response ratio, "
                "(w + s) / s, at every moment at which the policy order is needed. Here s is the number of ticks of "
                "the current C instruction of the process that it has not run yet: a process that takes an "
                "instruction `C<n>` has n of them, and every run step in which it runs that instruction "
                f"{ticks_off_text(spec)}.{reload_text(spec)} For example, a process that blocked at an I instruction "
                "has, when it wakes, all the ticks of "
                "the C instruction after that I instruction left. A process in the ready queue always has s of at "
                f"least 1. {wait}\n\n"
                "Response ratios are compared exactly, without division: the ratio of a process with w1 and s1 is "
                "higher than the ratio of a process with w2 and s2 when (w1 + s1) × s2 > (w2 + s2) × s1, and the "
                "two ratios are equal when (w1 + s1) × s2 = (w2 + s2) × s1.")

    def policy_text(self, spec, p):
        from staminabench.benchmarks.kernel_sim.describe import slice_text
        slices = (slice_text(spec, ticks_text(spec.slice)) if p["slices"] else
                  "There are no time slices, so no process expires.")
        return ("The scheduling policy is `HRRN`, highest response ratio next, in which every ready process has a "
                "response ratio (see Highest response ratio next). The policy order puts the processes of higher "
                "response ratio first, and processes of equal response ratio in queue order. " + slices
                + " The policy never preempts a running process.")

    def preempts(self, spec):
        return False

    def sliced(self, spec):
        return spec.param("hrrn", "slices")

    def uses_core_slice(self, spec):
        return spec.param("hrrn", "slices")
