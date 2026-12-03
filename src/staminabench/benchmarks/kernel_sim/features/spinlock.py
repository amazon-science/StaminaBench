"""Spin locks (see engine/features/spinlock.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.spinlock import COUNT
from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

MIN_SPIN, MAX_SPIN = 1, 6
COUNTS = ("TOTAL", "ROW")


def ticks_text(n: int) -> str:
    return "1 tick" if n == 1 else f"{n} ticks"


def count_text(count: str) -> str:
    if count == "TOTAL":
        return ("The spin count of a spinner is the number of ticks it has spun since it became a spinner. It keeps "
                "its spin count when it leaves its CPU and when it is dispatched again.")
    return ("The spin count of a spinner is the number of ticks it has spun since it was last dispatched: it is 0 "
            "when the process becomes a spinner, and it goes back to 0 whenever the spinner is dispatched.")


def count_change(count: str) -> str:
    """The summary of the change of `count` to this value."""
    if count == "TOTAL":
        return ("The spin count of a spinner now counts every tick it has spun since it became a spinner, instead of "
                "going back to 0 whenever it is dispatched")
    return ("The spin count of a spinner now goes back to 0 whenever it is dispatched, instead of counting every tick "
            "it has spun since it became a spinner")


class SpinlockDef(FeatureDef):
    NAME = "spinlock"
    TITLE = "Spin locks"
    ADDED = (f"The machine now has {COUNT} spin locks, which processes take with the new instruction O, spinning on "
             "their CPU while another process holds them, and release with the new instruction Z")

    def sample_params(self, spec, rnd):
        return {"spin": rnd.randint(2, 5), "count": rnd.choice(COUNTS)}

    def param_changes(self, spec, p, rnd):
        spin = rnd.choice([v for v in range(MIN_SPIN, MAX_SPIN + 1) if v != p["spin"] and abs(v - p["spin"]) <= 2])
        count = "ROW" if p["count"] == "TOTAL" else "TOTAL"
        return [ParamChange("spin", spin, f"A spinner now blocks when its spin count reaches {spin} instead of "
                                          f"{p['spin']}"),
                ParamChange("count", count, count_change(count))]

    def section(self, spec, p):
        sliced = spec.sliced()
        mutex = (" Spin locks are not mutexes: the rules of other sections about mutexes, their holders and their "
                 "wait queues do not apply to spin locks, their holders and their wait queues." if spec.has("mutex")
                 else "")
        slice_ = " it runs one tick of its time slice and" if sliced else ""
        expiry = (" A spinner that blocks does not expire. A spinner that takes s or goes on spinning is then checked "
                  "for expiry, as every process that is still on its CPU (see Ticks)." if sliced else "")
        leaves = ["expires"] if sliced else []
        leaves += ["is preempted"] if spec.preempts() else []
        leaves += ["is throttled (see CPU quotas)"] if spec.has("quota") else []
        leaves += ["is stopped (see Stopping and continuing)"] if spec.has("stop") else []
        listed = ", ".join(leaves[:-1]) + " or " + leaves[-1] if len(leaves) > 1 else "".join(leaves)
        example = f", for example when it {listed}," if leaves else ""
        return "\n\n".join([
            f"The machine has {COUNT} spin locks, numbered 1 and 2. A spin lock is free or held by one process, and "
            "it has a wait queue of blocked processes, in queue order. A process can hold both spin locks at once."
            + mutex,
            "When a process reaches `O<s>` while another process holds s, it becomes a spinner of s: the simulator "
            "writes `SPIN <process> <s>`. A spinner does not go on with its program: its current C instruction is "
            "the C instruction after the O instruction, with none of it run, and it runs no tick of it until it "
            "takes s. The process stays a spinner of s, in whatever state it is, until it takes s, blocks on s or "
            "terminates.",
            "A spinner spins in the run step of every tick in which it runs on its CPU (see Ticks): it runs no tick "
            f"of its current C instruction, but{slice_} its CPU time grows by 1, and its spin count grows by 1. "
            + count_text(p["count"]) + " A spinner that is not on a CPU does not spin. A spinner that leaves its "
            f"CPU without taking s or blocking on s{example} stays a spinner of s and spins again when it is next "
            "dispatched.",
            "In the completion step of every tick, every spinner that is on a CPU is handled at the turn of its CPU, "
            "after item 1 of that step" + (" and before the expiry check" if sliced else "") + " (see Ticks):\n\n"
            "1. When s is free, the spinner takes s: the simulator writes `SPIN_LOCK <process> <s>`, the process is "
            "no longer a spinner, and it goes on with its current C instruction, on the same CPU"
            + (" and in the same time slice" if sliced else "") + ".\n"
            f"2. Otherwise, when its spin count is {p['spin']} or more, it blocks: the simulator writes `BLOCK "
            "<process> SPIN`, the process leaves its CPU and joins the tail of the wait queue of s, and it is no "
            "longer a spinner. Its wait ends when it takes s at a release.\n"
            "3. Otherwise it goes on spinning.\n\n"
            "So among the spinners of a spin lock that is free, the one on the lowest-numbered CPU takes it, and each "
            "of the others blocks when its spin count has reached the limit, and goes on spinning otherwise. A process that becomes a spinner in the completion step is handled by these "
            "rules right after its O instruction, and it goes on spinning, since s is held and its spin count is 0."
            + expiry,
            "When a process releases s, the simulator writes `SPIN_UNLOCK <process> <s>`. Then, when the wait queue "
            "of s is not empty, the first process of the wait queue takes s at once: it leaves the wait queue and "
            "holds s, the simulator writes `SPIN_LOCK <process> <s>` for it, and its wait ends, so that it wakes "
            "(see Processes). It holds s also when a rule of the Processes section replaces its wakeup, and it goes "
            "on with its current C instruction when it next runs. When the wait queue of s is empty, s becomes free. "
            "A spinner never takes s at a release: it takes a free s only in a completion step, at the turn of its "
            "CPU, also later in the same completion step in which s became free.",
            self.counting_text(spec),
        ])

    def counting_text(self, spec) -> str:
        counts = ["its CPU counts the tick as busy (see Report)"]
        if spec.has("quota"):
            counts.append("the tick counts in the use of the group of the process and in the cpu of its group (see "
                          "CPU quotas)")
        if spec.has("cpulimit"):
            counts.append("the tick counts toward the CPU time limit (see CPU time limit)")
        if spec.has("wakeboost"):
            counts.append("the tick counts as a tick that the process ran for its wake boost (see Wake boost)")
        if spec.has("mlfq"):
            counts.append("under `MLFQ`, the tick counts toward the slice of the level of the process, so that a "
                          "spinner can expire and move down a level (see Multilevel feedback queue)")
        if spec.has("fair"):
            counts.append("under `FAIR`, the process adds its weight to its virtual runtime (see Fair scheduling)")
        if spec.has("timeline"):
            counts.append("in the timeline of its CPU, the CPU ran the process in that tick (see CPU timeline)")
        text = ("A tick in which a process spins is a tick in which it runs on its CPU, for every rule that counts "
                "such ticks or the CPU time, but it is not a tick of its C instruction: " + "; ".join(counts) + ".")
        skips = []
        if spec.has("switchcost"):
            skips.append("is in its switch (see Context switches)")
        if spec.has("idle"):
            skips.append("has wake ticks left (see Idle CPUs)")
        if skips:
            text += (f" A spinner that {' or '.join(skips)} does not run, so that it does not spin and its spin count "
                     "does not grow; it is on its CPU all the same, so that the completion step handles it as "
                     "above.")
        if spec.has("aging"):
            text += (" A spinner on its CPU is not in the ready queue, so that it does not age; it keeps its age while "
                     "it is on its CPU (see Aging).")
        others = []
        if spec.has("inherit"):
            others.append("they raise the priority of no process (see Priority inheritance)")
        if spec.has("deadlock"):
            others.append("they are in no deadlock (see Deadlock detection)")
        if others:
            text += (" Spinners and the processes in the wait queues of spin locks wait for no mutex: "
                     + " and ".join(others) + ".")
        return text

    def workload_notes(self, spec, p):
        return [f"In the instructions `O<s>` and `Z<s>`, s is a spin lock number, 1 or 2. A process never reaches "
                "`O<s>` while it holds spin lock s."]

    def events(self, spec, p):
        return [Event("SPIN", "process, spin lock", "The process began to spin on the spin lock."),
                Event("SPIN_LOCK", "process, spin lock", "The process took the spin lock."),
                Event("SPIN_UNLOCK", "process, spin lock", "The process released the spin lock.")]

    def block_reasons(self, spec, p):
        return [("SPIN", "a spinner that spun too long (see Spin locks)")]

    def instructions(self, spec, p):
        return [
            "`O<s>`: take spin lock s. When s is free, the process takes it: the simulator writes `SPIN_LOCK "
            "<process> <s>`, and the process goes on. When another process holds s, the process does not block, and "
            "it does not go on with the C instruction after the O instruction either: it becomes a spinner of s and "
            "stays on its CPU, `RUNNING` (see Spin locks).",
            "`Z<s>`: release spin lock s. When the process holds s, it releases s (see Spin locks) and goes on. When "
            "the process does not hold s, the instruction does nothing.",
        ]

    def step_notes(self, spec, p):
        slice_ = " it runs one tick of its time slice and" if spec.sliced() else ""
        between = "Between items 1 and 2" if spec.sliced() else "After item 1"
        return {"COMPLETION": ["For a process that is a spinner at the start of its turn (see Spin locks), item 1 does "
                               f"nothing, since it ran no tick of its current C instruction. {between}, every spinner "
                               "on the CPU, also one that became a spinner in item 1, takes its spin lock, blocks on it "
                               "or goes on spinning (see Spin locks)."],
                "RUN": [f"A spinner on a CPU spins for tick t (see Spin locks):{slice_} its CPU time grows by 1, but "
                        "it runs no tick of its current C instruction."]}

    def termination(self, spec, p):
        return ["The process is no longer a spinner, and it leaves the wait queue of a spin lock, if it is in one. "
                "Then each spin lock that it holds is released, in ascending order of spin lock number: for each "
                "one, the simulator writes `SPIN_UNLOCK <process> <s>`, and the spin lock passes to a waiting "
                "process or becomes free (see Spin locks)."]

    def proc_fields(self, spec, p):
        return ["spun is the number of ticks in which the process spun (see Spin locks)"]

    def report_lines(self, spec, p):
        return ["A line per spin lock, in ascending order: `SPINLOCK <s> <holder> <spinners> <waiting>`, where holder "
                "is the process that holds the spin lock at the end, or `-` when it is free, spinners is the number "
                "of spinners of it at the end, in whatever state, and waiting is the number of processes in its wait "
                "queue at the end."]

    def shape_program(self, gen, p, prog, focus):
        """One or two critical sections, each an O and most often a Z after it. A program with both spin locks
        reaches O1 before O2, so that no two processes wait for each other's spin lock."""
        if not gen.chance(0.85 if focus else 0.45):
            return prog
        locks = [1, 2] if focus and gen.chance(0.35) else [gen.rnd.randint(1, COUNT)]
        start = 0
        for s in locks:
            i = gen.rnd.choice([k for k in gen.c_positions(prog) if k >= start])
            prog = gen.insert(prog, i, f"O{s}")
            start = i + 2
            if gen.chance(0.9):
                j = gen.rnd.choice([k for k in gen.c_positions(prog) if k >= i + 2])
                prog = gen.insert(prog, j, f"Z{s}")
        return prog
