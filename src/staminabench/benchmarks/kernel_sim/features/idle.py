"""Idle CPUs (see engine/features/idle.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.switchcost import ticks_text

AFTERS = (1, 2, 3, 4)
WAKES = (1, 2, 3)


def restricted(spec) -> bool:
    from staminabench.benchmarks.kernel_sim.features import active
    return any(d.RESTRICTS_CPUS for d, _ in active(spec))


class IdleDef(FeatureDef):
    NAME = "idle"
    TITLE = "Idle CPUs"
    ADDED = ("A CPU that stays idle now goes to sleep, and a process dispatched on a sleeping CPU waits for it to "
             "wake up")

    def sample_params(self, spec, rnd):
        return {"after": rnd.choice(AFTERS[:3]), "wake": rnd.choice(WAKES[:2])}

    def param_changes(self, spec, p, rnd):
        after = rnd.choice([a for a in AFTERS if abs(a - p["after"]) == 1])
        wake = rnd.choice([w for w in WAKES if abs(w - p["wake"]) == 1])
        return [ParamChange("after", after, f"An awake CPU now goes to sleep when it has been idle for "
                                            f"{ticks_text(after)} in a row instead of {ticks_text(p['after'])}"),
                ParamChange("wake", wake, f"A process dispatched on a sleeping CPU now waits {ticks_text(wake)} for it "
                                          f"to wake up instead of {ticks_text(p['wake'])}")]

    def section(self, spec, p):
        slice_ = ", its time slice and" if spec.sliced() else " and"
        switch = spec.has("switchcost")
        wake = f"{p['wake']} wake tick" + ("s" if p["wake"] > 1 else "")
        reasons = "is in its switch (see Context switches) or has wake ticks left" if switch else "has wake ticks left"
        hotplug = (" These rules are for online CPUs. An offline CPU is neither awake nor asleep, and it has no idle "
                   "count (see CPU hotplug). A CPU that comes online is awake, with an idle count of 0."
                   ) if spec.has("hotplug") else ""
        can = " that it can run on" if restricted(spec) else ""
        events = "the `DISPATCH` event and the `SWITCH` event, if any" if switch else "the `DISPATCH` event"
        both = (" The wake ticks of a process and the ticks of its switch (see Context switches) pass at the same "
                "time: each run step in which it has some of either left takes one off each of them that is not over, "
                "and the process runs from the first run step in which it has neither left.") if switch else ""
        last = (" Once a process leaves a CPU on which it had wake ticks, that CPU is the CPU it last ran on (see "
                "Ticks), also when it ran no tick there.") if spec.cpu_pick == "LAST" and spec.cpus > 1 else ""
        return "\n\n".join([
            "Every CPU is awake or asleep, and at tick 0 every CPU is awake. A CPU holds a process when a process is "
            f"on it, also a process that does not run because it {reasons} (see below).",
            "Every awake CPU has an idle count, which starts at 0. In the run step, after the processes ran, the "
            "awake CPUs are taken in ascending order: an awake CPU that holds a process"
            f"{' or serves an interrupt in that step (see Interrupts)' if spec.has('irq') else ''} sets its count to "
            f"0, and {'every other awake CPU' if spec.has('irq') else 'an awake CPU that holds none'} adds 1 to its "
            f"count. When the count reaches {p['after']}, the CPU goes to "
            f"sleep: the simulator writes `CPU_SLEEP <cpu>`.{hotplug}",
            "A sleeping CPU is idle, and it stays asleep until a process is dispatched on it"
            f"{' or an interrupt joins its queue (see Interrupts)' if spec.has('irq') else ''}. In the dispatch step, "
            f"a process is dispatched on a sleeping CPU only when no awake CPU{can} is idle (see Ticks). When a "
            f"process is dispatched on a sleeping CPU, the CPU wakes up: the simulator writes `CPU_WAKE <cpu>` right "
            f"after {events}, and the CPU is awake from then on, with an idle count of 0.",
            f"A process dispatched on a sleeping CPU has {wake}. While it has wake ticks left, it is `RUNNING` and on "
            f"its CPU, but it does not run: in the run step, its current C instruction{slice_} its CPU "
            "time do not change, the CPU does not count the tick as busy, its ready time does not grow, and one of "
            "its wake ticks passes."
            f"{both} When the process leaves its CPU while it has wake ticks left, they are dropped.{last}" + (
                " For the rules of preemption, a process that has wake ticks left is a running process, and it can be "
                "preempted." if spec.preempts() else ""),
        ])

    def events(self, spec, p):
        return [Event("CPU_SLEEP", "CPU", "The CPU went to sleep."),
                Event("CPU_WAKE", "CPU", "The sleeping CPU woke up for the process dispatched on it"
                      + (" or for an interrupt." if spec.has("irq") else "."))]

    def step_notes(self, spec, p):
        if restricted(spec):
            choice = ("if the process can run on an awake idle CPU, the CPU is chosen by the rule above among the "
                      "awake idle CPUs it can run on, and else among the sleeping CPUs it can run on")
        else:
            choice = ("if an awake CPU is idle, the CPU is chosen by the rule above among the awake idle CPUs, and "
                      "else among the sleeping CPUs")
        return {
            "COMPLETION": ["The CPUs of this step include every CPU whose process had wake ticks left during tick "
                           "t−1, and for such a process that tick did not end its C instruction (see Idle CPUs)."],
            "DISPATCH": [f"When the first case chooses the CPU of a dispatched process, sleeping CPUs come last (see "
                         f"Idle CPUs): {choice}."],
            "RUN": ["A process that has wake ticks left does not run for tick t. At the end of this step, idle CPUs "
                    "can go to sleep (see Idle CPUs)."],
        }

    def report_lines(self, spec, p):
        return ["A line per CPU, in ascending order: `IDLE <cpu> <asleep> <wakeups>`, where asleep is the number of "
                "ticks t for which the CPU was asleep at the start of the run step of tick t, and wakeups is the "
                "number of `CPU_WAKE` events of the CPU."]
