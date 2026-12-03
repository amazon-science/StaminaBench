"""Context switches (see engine/features/switchcost.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

COSTS = (1, 2, 3)
MIGRATES = (0, 1, 2)


def ticks_text(n: int) -> str:
    return "no tick" if n == 0 else "1 tick" if n == 1 else f"{n} ticks"


class SwitchcostDef(FeatureDef):
    NAME = "switchcost"
    TITLE = "Context switches"
    ADDED = ("Dispatching a process on a CPU can now cost a context switch, ticks in which the process holds the CPU "
             "without running")

    def sample_params(self, spec, rnd):
        return {"cost": rnd.choice(COSTS), "migrate": rnd.choice(MIGRATES)}

    def param_changes(self, spec, p, rnd):
        cost = rnd.choice([c for c in COSTS if c != p["cost"]])
        changes = [ParamChange("cost", cost, f"A dispatch on a CPU whose last process was another one now costs a "
                                             f"switch of {ticks_text(cost)} instead of {ticks_text(p['cost'])}")]
        if spec.cpus > 1:
            migrate = rnd.choice([m for m in MIGRATES if m != p["migrate"]])
            changes.append(ParamChange("migrate", migrate, f"A dispatch on another CPU than the one the process last "
                                                           f"left now adds {ticks_text(migrate)} to its switch instead "
                                                           f"of {ticks_text(p['migrate'])}"))
        return changes

    def section(self, spec, p):
        slice_ = ", its time slice and" if spec.sliced() else " and"
        another = (f"{ticks_text(p['cost'])} when the last process dispatched on that CPU before it is another process, "
                   "also one that has terminated since, and none when no process was dispatched on that CPU before or "
                   "the last one was this process")
        if p["migrate"]:
            cost = (f"When a process is dispatched on a CPU, its switch has the ticks of both of these rules: "
                    f"{another}; and {ticks_text(p['migrate'])} when the process has left a CPU before and the CPU it "
                    "left last is another CPU, and none otherwise.")
        else:
            cost = f"When a process is dispatched on a CPU, its switch has {another}."
        names = (["the CPU it left last"] if p["migrate"] else []) + (
            ["the CPU it last ran on (see Ticks)"] if spec.cpu_pick == "LAST" and spec.cpus > 1 else [])
        last = (" A process that was on a CPU only for a switch has still been on that CPU: once it leaves it, that "
                f"CPU is {' and '.join(names)}.") if names else ""
        offline = (" A CPU keeps its last dispatched process while it is offline (see CPU hotplug)."
                   if spec.has("hotplug") else "")
        return "\n\n".join([
            "A dispatch can cost a context switch: a number of ticks in which the dispatched process is on its CPU "
            "but does not run. " + cost + offline,
            "When the switch has at least one tick, the simulator writes `SWITCH <process> <ticks>` right after the "
            "`DISPATCH` event, with the number of ticks of the switch.",
            "While its switch lasts, the process is `RUNNING` and on its CPU, so that the CPU is not idle, but it "
            f"does not run: in the run step, its current C instruction{slice_} its CPU time do not "
            "change, the CPU does not count the tick as busy, and one tick of the switch passes. The process is not "
            "in the ready queue, so that its ready time does not grow either. The process runs "
            "from the first run step after its switch on. When it leaves its CPU before its switch is over, the "
            "rest of the switch is dropped." + last + (
                " For the rules of preemption, a process in its switch is a running process, and it can be preempted."
                if spec.preempts() else ""),
        ])

    def events(self, spec, p):
        return [Event("SWITCH", "process, ticks", "The process starts a context switch of that many ticks.")]

    def step_notes(self, spec, p):
        return {"COMPLETION": ["The CPUs of this step include every CPU whose process was in its switch during tick "
                               "t−1, and for such a process that tick did not end its C instruction (see Context "
                               "switches)."],
                "RUN": ["A process that is in its switch does not run for tick t (see Context switches)."]}

    def proc_fields(self, spec, p):
        return ["switch is the number of ticks that the process spent in context switches: the run steps in which "
                "it was in its switch"]
