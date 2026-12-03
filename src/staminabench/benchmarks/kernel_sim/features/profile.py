"""Profile (see engine/features/profile.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

PERIODS = range(3, 7)
ORDERS = ("CREATION", "SAMPLES")


def order_text(order: str) -> str:
    return "in creation order" if order == "CREATION" else "from the most samples to the fewest"


class ProfileDef(FeatureDef):
    NAME = "profile"
    TITLE = "Profile"
    ADDED = "The simulator now samples at regular ticks which processes the CPUs run, and the report counts the samples"

    def sample_params(self, spec, rnd):
        return {"period": rnd.choice(PERIODS), "order": rnd.choice(ORDERS)}

    def param_changes(self, spec, p, rnd):
        period = rnd.choice([v for v in PERIODS if v != p["period"]])
        order = "SAMPLES" if p["order"] == "CREATION" else "CREATION"
        return [ParamChange("period", period, f"The profile now takes a sample every {period} ticks, instead of "
                                              f"every {p['period']} ticks"),
                ParamChange("order", order, f"The profile lines of the report now come {order_text(order)}, instead "
                                            f"of {order_text(p['order'])}")]

    def section(self, spec, p):
        loadavg = ", the `LOAD` line of the tick included (see Load average)" if spec.has("loadavg") else ""
        held = []
        if spec.has("switchcost"):
            held.append("in its switch (see Context switches)")
        if spec.has("idle"):
            held.append("with wake ticks left (see Idle CPUs)")
        not_run = (f" A process {' or '.join(held)} is on its CPU but does not run, so that its CPU has `-` in such "
                   "a tick." if held else "")
        offline = " An offline CPU has `-` (see CPU hotplug)." if spec.has("hotplug") else ""
        return (f"The profile takes a sample at every tick t that is a multiple of {p['period']}, from tick 0 on, at "
                f"the end of the run step of tick t, after everything else in that step{loadavg}. The tick at which "
                "the simulation ends has no run step, and so no sample. The simulator writes the sample as one event "
                "line `SAMPLE <process> ...`, with one name per CPU, in ascending order of CPU, separated by single "
                "spaces: the process that ran on the CPU in the run step of tick t, so that its CPU time grew, or `-` "
                f"when no process ran on the CPU in that step.{not_run}{offline}\n\n"
                "The samples of a process are the number of samples that named it, 0 for a process that no sample "
                "named.")

    def events(self, spec, p):
        return [Event("SAMPLE", "processes", "The process that ran on each CPU at a sample, or `-` (see Profile).")]

    def step_notes(self, spec, p):
        then = "Then, after" if spec.has("loadavg") else "At the end of this step, after"
        return {"RUN": [f"{then} everything else in this step, the profile takes a sample when t is a multiple of "
                        f"{p['period']} (see Profile)."]}

    def report_lines(self, spec, p):
        order = ("in the order in which the processes were created" if p["order"] == "CREATION" else
                 "from the process with the most samples to the one with the fewest, and processes with equal "
                 "samples in the order in which they were created")
        return [f"A line per process, {order}: `PROFILE <process> <samples>`, where samples is the number of samples "
                "of the process (see Profile)."]
