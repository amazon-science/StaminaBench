"""Power cap (see engine/features/powercap.py)."""

from staminabench.benchmarks.kernel_sim.features.affinity import MAX_CPUS
from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange


def cpus_text(n: int) -> str:
    return "1 CPU" if n == 1 else f"{n} CPUs"


def not_running(spec) -> list:
    """Phrases of the processes that are on a CPU without running in a tick, by the features on."""
    return ((["one in its switch (see Context switches)"] if spec.has("switchcost") else [])
            + (["one with wake ticks left (see Idle CPUs)"] if spec.has("idle") else [])
            + (["one on a CPU that serves an interrupt (see Interrupts)"] if spec.has("irq") else []))


class PowercapDef(FeatureDef):
    NAME = "powercap"
    TITLE = "Power cap"
    ADDED = ("The machine now has a power cap, the most CPUs that take processes in the dispatch step, which the new "
             "command POWER sets")

    def available(self, spec):
        return spec.cpus > 1

    def sample_params(self, spec, rnd):
        return {"max": rnd.randint(1, max(1, spec.cpus - 1))}

    def param_changes(self, spec, p, rnd):
        values = [v for v in range(1, spec.cpus + 1) if v != p["max"]]
        if not values:
            return []
        v = rnd.choice(values)
        return [ParamChange("max", v, f"The power cap at tick 0 is now {cpus_text(v)} instead of "
                                      f"{cpus_text(p['max'])}")]

    def section(self, spec, p):
        from staminabench.benchmarks.kernel_sim.describe import and_list
        others = not_running(spec)
        holds = (f"A CPU holds a process when a process is on it, also a process that does not run in the tick, such "
                 f"as {and_list(others, 'or')}." if others else "A CPU holds a process when a process is on it.")
        if spec.has("hotplug"):
            holds += (" An offline CPU holds no process, and it never counts as idle (see CPU hotplug); the cap can be "
                      "larger than the number of online CPUs.")
        sleeping = (", also a sleeping one (see Idle CPUs)" if spec.has("idle") else "")
        parts = [
            f"The machine has a power cap, a number of CPUs, which is {p['max']} at tick 0. {holds} In the dispatch "
            f"step, while at least as many CPUs hold a process as the cap, no CPU counts as idle{sleeping}, so that "
            "no process is dispatched on an idle CPU (see Ticks). Each dispatch on an idle CPU makes one more CPU "
            "hold a process, so that the dispatch step stops dispatching processes on idle CPUs once as many CPUs "
            "hold a process as the cap. The cap counts every CPU that holds a process, whatever process "
            "it holds" + (" and whatever the CPU lists of the processes (see CPU affinity)." if spec.has("affinity")
                          else "."),
            "The cap never makes a process leave its CPU. When more CPUs hold a process than the cap, they keep "
            "their processes, and no process is dispatched on an idle CPU until fewer CPUs hold a process than the "
            "cap.",
        ]
        if spec.preempts():
            parts.append("A preemption does not change the number of CPUs that hold a process, since the preempting "
                         "process takes the CPU of the preempted one. So while the cap keeps the idle CPUs from "
                         "counting as idle, the first process in policy order can preempt a running process, by the "
                         "rules of preemption, as when no CPU is idle.")
        if spec.has("idle"):
            parts.append("The cap does not change the idle counts (see Idle CPUs): an awake CPU that holds no process "
                         "adds 1 to its idle count in the run step, also while the cap keeps it from counting as "
                         "idle, so that it can go to sleep.")
        parts.append("A POWER command sets the cap to its max: the simulator writes `POWER_CAP <max>`, also when the "
                     "cap does not change, and the new cap holds from then on, so that it already counts in the "
                     "dispatch step of the same tick.")
        return "\n\n".join(parts)

    def commands(self, spec, p):
        return ["`POWER at=<tick> max=<n>` sets the power cap (see Power cap)."]

    def workload_notes(self, spec, p):
        return [f"The max of a POWER command is a number from 1 to {MAX_CPUS}."]

    def events(self, spec, p):
        return [Event("POWER_CAP", "max", "A POWER command set the power cap.")]

    def step_notes(self, spec, p):
        return {"DISPATCH": ["While at least as many CPUs hold a process as the power cap, no CPU counts as idle in "
                             "this step (see Power cap)."]}

    def report_lines(self, spec, p):
        return ["`POWER <cap> <full>`, where cap is the power cap at the end, and full is the number of ticks at the "
                "end of whose dispatch step at least as many CPUs held a process as the cap."]

    def extra_commands(self, gen, p, focus):
        out = []
        for _ in range(gen.rnd.randint(1, 3) if focus else int(gen.chance(0.5))):
            at = gen.rnd.randint(1, 20)
            top = gen.spec.cpus if gen.chance(0.85) else MAX_CPUS
            out.append((at, f"POWER at={at} max={gen.rnd.randint(1, top)}"))
        return out
