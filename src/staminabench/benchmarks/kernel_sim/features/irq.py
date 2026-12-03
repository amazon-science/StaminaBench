"""Interrupts (see engine/features/irq.py)."""

from staminabench.benchmarks.kernel_sim.features.affinity import MAX_CPUS
from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

DEPTHS = (1, 2, 3)
MAX_TICKS = 4


def interrupts_text(n: int) -> str:
    return "1 interrupt" if n == 1 else f"{n} interrupts"


def avoid_text(avoid: bool) -> str:
    return "does not count as idle" if avoid else "counts as idle"


class IrqDef(FeatureDef):
    NAME = "irq"
    TITLE = "Interrupts"
    ADDED = ("CPUs can now get interrupts with the new command IRQ, and a process on a CPU that serves an interrupt "
             "does not run")

    def sample_params(self, spec, rnd):
        return {"depth": rnd.choice(DEPTHS), "avoid": rnd.random() < 0.5}

    def param_changes(self, spec, p, rnd):
        depth = rnd.choice([d for d in DEPTHS if abs(d - p["depth"]) == 1])
        return [
            ParamChange("depth", depth, f"The interrupt queue of a CPU now holds at most {interrupts_text(depth)} "
                                        f"instead of {interrupts_text(p['depth'])}"),
            ParamChange("avoid", not p["avoid"], f"A CPU without a process whose interrupt queue is not empty now "
                                                 f"{avoid_text(not p['avoid'])} in the dispatch step"),
        ]

    def section(self, spec, p):
        from staminabench.benchmarks.kernel_sim.describe import and_list
        sliced = spec.sliced()
        hotplug = spec.has("hotplug")
        queue = (
            "Every CPU has an interrupt queue, which holds the interrupts that the CPU has not finished, in the order "
            "in which they came; at tick 0 every queue is empty. An IRQ command gives a CPU an interrupt of its "
            "ticks. When the machine has no CPU of that number, or when the queue of the CPU already holds "
            f"{interrupts_text(p['depth'])}, the interrupt is lost: the simulator writes `IRQ_LOST <cpu>`, and "
            "nothing else happens. Otherwise the interrupt joins the tail of the queue of the CPU, and the simulator "
            "writes `IRQ <cpu> <ticks>`.")
        if spec.has("idle"):
            queue += (" When an interrupt joins the queue of a sleeping CPU (see Idle CPUs), the CPU wakes up at "
                      "once: the simulator writes `CPU_WAKE <cpu>` right after the `IRQ` event, and the CPU is awake "
                      "from then on, with an idle count of 0.")
        if hotplug:
            queue += (" An offline CPU takes interrupts in its queue as an online one does (see CPU hotplug)"
                      + (", and it is neither awake nor asleep, so that it does not wake up." if spec.has("idle")
                         else "."))
        offline = (" An offline CPU serves no interrupt: its queue stays as it is while the CPU is offline, and the "
                   "CPU goes on serving it from the first run step in which it is online again.") if hotplug else ""
        serve = (
            "In the run step of every tick, every CPU whose queue is not empty" + (" and that is online" if hotplug
                                                                                 else "") +
            " serves one tick of the first interrupt of its queue. When that interrupt has had all its ticks, it "
            "leaves the queue at the end of that run step, and the CPU serves the next interrupt from the next run "
            "step on. So an interrupt of n ticks that joins an empty queue at tick t is served in the run steps of "
            f"ticks t to t + n − 1, and leaves the queue in the run step of tick t + n − 1.{offline} The end check "
            "does not wait for interrupts: the simulation can end while queues are not empty.")
        changed = and_list(["its current C instruction"] + (["its time slice"] if sliced else []) + ["its CPU time"])
        not_run = (
            "A CPU that serves an interrupt in a run step runs no process in that step. A process on that CPU stays "
            "`RUNNING` and on its CPU, so that the CPU is not idle, but it does not run for that tick: "
            f"{changed} do not change, and the CPU does not count the tick as busy (see Report). The process is not "
            "in the ready queue, so that its ready time does not grow either. A process never runs in a run step in "
            "which its CPU serves an interrupt, also when another rule would let it run in that step; it runs again "
            "from the first run step in which its CPU serves no interrupt, when the other rules let it.")
        passing = ([" its switch (see Context switches)"] if spec.has("switchcost") else []) + (
            [" its wake ticks (see Idle CPUs)"] if spec.has("idle") else [])
        if passing:
            not_run += (f" The interrupt does not stop{' or'.join(passing)}: such a run step takes one tick off "
                        f"{'each of them that is' if len(passing) > 1 else 'it, if it is'} not over, as when the CPU "
                        "serves no interrupt.")
        counts = []
        if spec.has("spinlock"):
            counts.append("a spinner on that CPU does not spin, so that its spin count does not grow (see Spin locks)")
        if spec.has("quota"):
            counts.append("the tick does not count in the use of the group of the process (see CPU quotas)")
        if spec.has("timeline"):
            counts.append("in the timeline of the CPU, the CPU ran no process in that tick (see CPU timeline)")
        if spec.has("profile"):
            counts.append("a sample of that tick has `-` for the CPU (see Profile)")
        not_run += (" A tick in which a process does not run because its CPU serves an interrupt counts for no "
                    "rule that counts the ticks in which a process runs or its CPU time"
                    + (": " + "; ".join(counts) if counts else "") + ".")
        if spec.preempts():
            not_run += (" For the rules of preemption, a process on a CPU that serves an interrupt is a running "
                        "process, and it can be preempted.")
        if spec.cpu_pick == "LAST" and spec.cpus > 1:
            not_run += (" A process that was on a CPU only while the CPU served interrupts has still been on that CPU: "
                        "once it leaves it, that CPU is the CPU it last ran on (see Ticks), also when it ran no tick "
                        "there.")
        if p["avoid"]:
            dispatch = ("In the dispatch step, a CPU whose queue is not empty does not count as idle, so that no "
                        "process is dispatched on it (see Ticks). A process that is on a CPU when an interrupt joins "
                        "its queue stays on it.")
        else:
            dispatch = ("In the dispatch step, a CPU without a process counts as idle whatever its queue holds, so "
                        "that a process can be dispatched on a CPU that serves interrupts; it does not run in the run "
                        "steps in which its CPU serves one.")
        return "\n\n".join([queue, serve, not_run, dispatch])

    def commands(self, spec, p):
        return ["`IRQ at=<tick> cpu=<cpu> ticks=<n>` gives a CPU an interrupt of n ticks (see Interrupts)."]

    def workload_notes(self, spec, p):
        return [f"The cpu of an IRQ command is a CPU number from 0 to {MAX_CPUS - 1}, and the machine need not have "
                f"that CPU. Its ticks is a number from 1 to {MAX_TICKS}."]

    def events(self, spec, p):
        return [Event("IRQ", "CPU, ticks", "An interrupt of that many ticks joined the interrupt queue of the CPU."),
                Event("IRQ_LOST", "CPU", "An IRQ command named a CPU that the machine does not have, or one whose "
                                         "interrupt queue was full.")]

    def step_notes(self, spec, p):
        notes = {
            "COMPLETION": ["The CPUs of this step include every CPU whose process did not run during tick t−1 "
                           "because the CPU served an interrupt, and for such a process that tick did not end its C "
                           "instruction (see Interrupts)."],
            "RUN": ["A process on a CPU that serves an interrupt does not run for tick t, and every CPU with an "
                    "interrupt serves one tick of it (see Interrupts)."],
        }
        if p["avoid"]:
            notes["DISPATCH"] = ["A CPU whose interrupt queue is not empty does not count as idle in this step (see "
                                 "Interrupts)."]
        return notes

    def report_lines(self, spec, p):
        return ["A line per CPU, in ascending order: `INTR <cpu> <served> <lost>`, where served is the number of run "
                "steps in which the CPU served an interrupt, and lost is the number of `IRQ_LOST` events of the "
                "CPU."]

    def extra_commands(self, gen, p, focus):
        n = gen.spec.cpus
        out = []
        for _ in range(gen.rnd.randint(2, 5) if focus else gen.rnd.randint(0, 2)):
            cpu = gen.rnd.randint(0, n - 1) if n == MAX_CPUS or gen.chance(0.9) else gen.rnd.randint(n, MAX_CPUS - 1)
            at = gen.rnd.randint(0, 20)
            out.append((at, f"IRQ at={at} cpu={cpu} ticks={gen.rnd.randint(1, MAX_TICKS)}"))
            if focus and gen.chance(0.4):  # a second interrupt soon after, to fill the queue
                later = at + gen.rnd.randint(0, 2)
                out.append((later, f"IRQ at={later} cpu={cpu} ticks={gen.rnd.randint(1, MAX_TICKS)}"))
        return out
