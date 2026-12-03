"""Load average (see engine/features/loadavg.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

PERIODS = range(3, 9)
KS = range(2, 9)


def on_cpu_note(spec) -> str:
    """The sentence on a process that is on its CPU but does not run in a tick, when a feature allows it."""
    why = []
    if spec.has("switchcost"):
        why.append("in its switch (see Context switches)")
    if spec.has("idle"):
        why.append("with wake ticks left (see Idle CPUs)")
    return (f" A process {' or '.join(why)} is `RUNNING`, although it does not run in that tick." if why else "")


class LoadavgDef(FeatureDef):
    NAME = "loadavg"
    TITLE = "Load average"
    ADDED = "The simulator now writes the load of the machine and its moving average at regular ticks"

    def sample_params(self, spec, rnd):
        return {"period": rnd.randint(4, 6), "k": rnd.randint(2, 6), "blocked": rnd.random() < 0.5}

    def param_changes(self, spec, p, rnd):
        period = rnd.choice([v for v in PERIODS if v != p["period"] and abs(v - p["period"]) <= 2])
        k = rnd.choice([v for v in KS if v != p["k"] and abs(v - p["k"]) <= 2])
        blocked = ("The load now also counts the `BLOCKED` processes" if not p["blocked"] else
                   "The load now leaves out the `BLOCKED` processes")
        return [ParamChange("period", period, f"The load is now written every {period} ticks, instead of every "
                                              f"{p['period']} ticks"),
                ParamChange("k", k, f"The load average now has k = {k}, instead of k = {p['k']}"),
                ParamChange("blocked", not p["blocked"], blocked)]

    def section(self, spec, p):
        period, k = p["period"], p["k"]
        states = "`READY`, `RUNNING` or `BLOCKED`" if p["blocked"] else "`READY` or `RUNNING`"
        stopped = (" A stopped process that is blocked counts, since its state is `BLOCKED` (see Stopping and "
                   "continuing)." if p["blocked"] and spec.has("stop") else "")
        return (f"The load is sampled at every tick t that is a multiple of {period}, from tick 0 on, at the end of "
                "the run step of tick t, after everything else in that step. The tick at which the simulation ends "
                "has no run step, and so no sample. At a sample, the simulator writes `LOAD <n> <average>`, where n "
                f"is the load: the number of processes whose state is {states} at that moment.{stopped}"
                f"{on_cpu_note(spec)} No process in another state counts.\n\n"
                "The average is the load average, a number. It is 0 at the start of the simulation, and it changes "
                f"only when the load is sampled: then it becomes ⌊(a × (k − 1) + 100 × n) / k⌋ with k = {k}, that is "
                f"⌊(a × {k - 1} + 100 × n) / {k}⌋, where a is the average before the sample and n the load that is "
                "sampled. The `LOAD` line gives the new average.")

    def events(self, spec, p):
        return [Event("LOAD", "load, average", "The load and the load average at a sample (see Load average).")]

    def step_notes(self, spec, p):
        return {"RUN": [f"At the end of this step, after everything else in it, the load is sampled when t is a "
                        f"multiple of {p['period']} (see Load average)."]}
