"""CPU speeds (see engine/features/speed.py)."""

from staminabench.benchmarks.kernel_sim.features.affinity import MAX_CPUS
from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange

SPEEDS = (1, 2, 3)


class SpeedDef(FeatureDef):
    NAME = "speed"
    TITLE = "CPU speeds"
    ADDED = ("The CPUs now have speeds: in each tick, a process on a CPU of speed s runs up to s ticks of its C "
             "instruction")

    def sample_params(self, spec, rnd):
        while True:
            speeds = [rnd.choice((1, 1, 2, 2, 3)) for _ in range(MAX_CPUS)]
            if any(s > 1 for s in speeds[:spec.cpus]) and (spec.cpus == 1 or 1 in speeds[:spec.cpus]):
                return {"speeds": speeds}

    def param_changes(self, spec, p, rnd):
        cpu = rnd.randrange(spec.cpus)
        old = p["speeds"][cpu]
        new = rnd.choice([s for s in SPEEDS if s != old])
        speeds = list(p["speeds"])
        speeds[cpu] = new
        return [ParamChange("speeds", speeds, f"CPU {cpu} now has speed {new} instead of {old}")]

    def section(self, spec, p):
        from staminabench.benchmarks.kernel_sim.describe import and_list
        speeds = and_list([f"CPU {c} has speed {p['speeds'][c]}" for c in range(spec.cpus)])
        extra = ", and more after a reload (see I/O cost)" if spec.has("iocost") else ""
        once = and_list(["its CPU time"] + (["the ticks it runs in its time slice"] if spec.sliced() else [])
                        + ["the busy ticks of its CPU (see Report)"])
        parts = [
            "Every CPU has a speed, the most ticks of a C instruction that a process runs on it in one tick: "
            f"{speeds}.",
            f"The ticks of a C instruction are units of work: an instruction `C<n>` has n of them{extra}. When a "
            "process runs for a tick on a CPU of speed s, it runs min(s, k) ticks of its current C instruction, "
            "where k is the number of ticks of the instruction that it has not run yet. It ends the instruction in "
            "the run step in which it runs the last of them, so that a process can end `C<n>` in fewer than n "
            "ticks: this takes the place of the rule of the Instructions section that a process ends `C<n>` when it "
            "has run on a CPU for n ticks. For example, a process that runs `C5` on a CPU of speed 2 ends it in its "
            "third tick on that CPU: it runs 2 ticks of it in each of the first two, and the last one in the "
            "third.",
            "Only the ticks of the C instruction depend on the speed: waits, such as those of I instructions, take "
            "as many ticks whatever the CPU. Every other count of the ticks in which a process runs grows by 1 in "
            f"each such tick, whatever the speed of its CPU: {once} grow by 1, and so "
            "does every count of the ticks run or of the CPU time in the rules of this specification.",
        ]
        policies = ((["the policies `SJF` and `SRTF` (see Shortest job first)"] if spec.has("sjf") else [])
                    + (["the policy `HRRN` (see Highest response ratio next)"] if spec.has("hrrn") else []))
        if policies:
            parts[-1] += (f" The ticks left of a process for {and_list(policies)} are the ticks of its current C "
                          "instruction that it has not run yet, by the count of this section.")
        not_run = (["a spinner (see Spin locks)"] if spec.has("spinlock") else []) + (
            ["a process in its switch (see Context switches)"] if spec.has("switchcost") else []) + (
            ["a process with wake ticks left (see Idle CPUs)"] if spec.has("idle") else []) + (
            ["a process on a CPU that serves an interrupt (see Interrupts)"] if spec.has("irq") else [])
        if not_run:
            parts[-1] += (f" Whatever the speed of its CPU, {and_list(not_run, 'or')} runs no tick of its C "
                          "instruction.")
        if spec.has("spinlock"):
            parts[-1] += " The spin count of a spinner grows by 1 in each tick in which it spins, whatever the speed."
        return "\n\n".join(parts)

    def step_notes(self, spec, p):
        return {"RUN": ["On a CPU of speed s, a process that runs for tick t runs up to s ticks of its current C "
                        "instruction instead of one (see CPU speeds)."]}

    def report_lines(self, spec, p):
        return ["A line per CPU, in ascending order: `SPEED <cpu> <speed> <work>`, where speed is the speed of the "
                "CPU and work is the number of ticks of C instructions that processes ran on it."]


def ticks_off_text(spec) -> str:
    """What a run step takes off the ticks left of a C instruction, for the texts of the policies that read them."""
    if spec.has("speed"):
        return ("takes off the ticks of it that the process runs in that step, up to the speed of its CPU (see CPU "
                "speeds)")
    return "takes 1 off"
