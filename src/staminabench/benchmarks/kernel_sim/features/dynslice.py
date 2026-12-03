"""Load-dependent time slices (see engine/features/dynslice.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.slicegrow import sources_text
from staminabench.benchmarks.kernel_sim.features.wakeboost import ticks_text

TARGETS = range(4, 17)
MINS = range(1, 4)
MODES = ("REPLACE", "CAP")
BEFORE = ("slices", "slicegrow")  # the features whose rules of the slice length come before this one


def mode_text(mode: str) -> str:
    if mode == "REPLACE":
        return "the load slice"
    return "the smaller of the load slice and the length by the rules before"


def states_text(spec) -> str:
    """Which processes on a CPU are RUNNING without running, and the states in which the other processes do not
    count."""
    from staminabench.benchmarks.kernel_sim.describe import and_list
    on_cpu = (["in its switch (see Context switches)"] if spec.has("switchcost") else []) + (
        ["with wake ticks left (see Idle CPUs)"] if spec.has("idle") else [])
    running = f" A process {and_list(on_cpu, 'or')} is `RUNNING` and counts." if on_cpu else ""
    states = ["`BLOCKED`"] + (["`STOPPED`"] if spec.has("stop") else []) + (
        ["`MEMWAIT`"] if spec.has("memory") else []) + (["`HELD`"] if spec.has("maxprocs") else [])
    return (f"{running} The other processes in every other state do not count, such as {and_list(states)} ones, "
            "and terminated ones.")


class DynsliceDef(FeatureDef):
    NAME = "dynslice"
    TITLE = "Load-dependent time slices"
    ADDED = "The length of a time slice now depends on the number of processes that are ready or running"

    def sample_params(self, spec, rnd):
        return {"target": rnd.randint(8, 14), "min": rnd.choice((1, 2)), "mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        target = rnd.choice([v for v in TARGETS if abs(v - p["target"]) == 2])
        least = rnd.choice([v for v in MINS if abs(v - p["min"]) == 1])
        mode = "CAP" if p["mode"] == "REPLACE" else "REPLACE"
        return [ParamChange("target", target, f"The load slice is now computed from a target of {target} ticks, "
                                              f"instead of {p['target']}"),
                ParamChange("min", least, f"The load slice is now at least {ticks_text(least)}, instead of "
                                          f"{p['min']}"),
                ParamChange("mode", mode, f"The length of a time slice is now {mode_text(mode)}, instead of "
                                          f"{'the load slice alone' if mode == 'CAP' else 'the smaller of the two'}")]

    def section(self, spec, p):
        if p["mode"] == "REPLACE":
            length = (f"The length of the time slice of the process at that check is the load slice. It takes the "
                      f"place of the length that {sources_text(spec, BEFORE)}, which does not count then")
        else:
            length = ("The length of the time slice of the process at that check is the smaller of the load slice "
                      f"and L, where L is the length that {sources_text(spec, BEFORE)} for the process")
        fork = " or that an F instruction created" if spec.has("fork") else ""
        return ("Whenever the completion step checks whether a process has run a whole time slice, the simulator "
                "first counts the load n. The process whose time slice is measured always counts as one, in "
                "whatever state it is. Each other process counts as one when it is `READY` or `RUNNING` at that "
                "moment." + states_text(spec) + " At a check in the completion step, everything that the step did "
                "before the check counts, on the CPUs handled before and in the instruction that the process itself "
                "took just before: a process that terminated or blocked no longer counts, a process that expired "
                f"counts as `READY`, and a process that entered the ready queue counts, for example one that "
                f"woke{fork}.\n\n"
                f"The load slice is max({p['min']}, ⌊{p['target']} / n⌋). {length}. A process has run a whole time "
                "slice when the number of ticks that it has run in its time slice is at least this length.\n\n"
                "These rules apply to every scheduling policy with time slices. A policy without time slices is not "
                "affected.")
