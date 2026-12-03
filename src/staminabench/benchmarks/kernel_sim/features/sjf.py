"""The policies SJF and SRTF (see engine/features/sjf.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.iocost import reload_text
from staminabench.benchmarks.kernel_sim.features.speed import ticks_off_text

TIES = ("QUEUE", "URGENCY")
MARGINS = range(1, 4)


def ties_text(ties: str) -> str:
    """The clause of the policy order on processes with equally many ticks left."""
    if ties == "QUEUE":
        return "and processes with equally many ticks left in queue order"
    return ("and among processes with equally many ticks left it puts the more urgent ones first (see Processes), and "
            "equally urgent ones in queue order")


def ties_summary(ties: str) -> str:
    return "in queue order" if ties == "QUEUE" else "the more urgent first"


def more_ticks(k: int) -> str:
    return "1 more tick" if k == 1 else f"{k} more ticks"


class SjfDef(FeatureDef):
    NAME = "sjf"
    TITLE = "Shortest job first"
    POLICIES = ("SJF", "SRTF")
    ADDED = ("Two new scheduling policies, `SJF`, shortest job first, and `SRTF`, shortest remaining time first, are "
             "added, and `SJF` is now in force")

    def sample_params(self, spec, rnd):
        return {"ties": rnd.choice(TIES), "margin": rnd.choice(MARGINS)}

    def param_changes(self, spec, p, rnd):
        if spec.policy not in self.POLICIES:
            return []
        ties = "URGENCY" if p["ties"] == "QUEUE" else "QUEUE"
        changes = [ParamChange("ties", ties, f"Under the policies `SJF` and `SRTF`, processes with equally many ticks "
                                             f"left now come {ties_summary(ties)}, instead of "
                                             f"{ties_summary(p['ties'])}")]
        if spec.policy == "SRTF":
            margin = rnd.choice([v for v in MARGINS if v != p["margin"]])
            changes.append(ParamChange("margin", margin, f"Under the `SRTF` policy, a process now preempts a running "
                                                         f"process that has at least {more_ticks(margin)} left than "
                                                         f"it, instead of {more_ticks(p['margin'])}"))
        return changes

    def section(self, spec, p):
        return ("The scheduling policies `SJF`, shortest job first, and `SRTF`, shortest remaining time first, put "
                "the ready processes in policy order by their ticks left. The ticks left of a process are the ticks "
                "of its current C instruction that it has not run yet: a process that takes an instruction `C<n>` "
                f"has n ticks left, and every run step in which it runs that instruction {ticks_off_text(spec)}."
                f"{reload_text(spec)} Only the "
                "current C instruction counts, not the rest of the program. For example, a process that blocked at "
                "an I instruction has, when it wakes, all the ticks of the C instruction after that I instruction "
                "left, and a process that has just been created has all the ticks of its first C instruction left.\n\n"
                "The ticks left are those of the moment at which the policy order is needed or a victim is chosen. "
                "In the dispatch step, every process in the ready queue or on a CPU has at least 1 tick left: a "
                "process whose tick ended its C instruction took its next instruction in the completion step.")

    def policy_text(self, spec, p):
        from staminabench.benchmarks.kernel_sim.describe import preemption_text
        name = ("`SJF`, shortest job first" if spec.policy == "SJF" else "`SRTF`, shortest remaining time first")
        text = (f"The scheduling policy is {name} (see Shortest job first). The policy order puts the processes "
                f"with fewer ticks left first, {ties_text(p['ties'])}. "
                "There are no time slices, so no process expires.")
        if spec.policy == "SJF":
            return text + " The policy never preempts a running process."
        return (text + "\n\n"
                "The policy preempts. In the dispatch step, when no process of the ready queue can be dispatched, "
                "the first process in policy order preempts the running process with the most ticks left if that "
                f"process has at least {more_ticks(p['margin'])} left than the first process (see Ticks). Among "
                "running processes with equally many ticks left, it preempts the one on the highest-numbered CPU. "
                + preemption_text(spec))

    def preempts(self, spec):
        return spec.policy == "SRTF"

    def sliced(self, spec):
        return False

    def uses_core_slice(self, spec):
        return False
