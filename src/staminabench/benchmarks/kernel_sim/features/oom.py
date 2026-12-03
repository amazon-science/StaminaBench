"""Out of memory (see engine/features/oom.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

LIMITS = range(2, 9)
VICTIMS = ("LARGEST", "NEWEST")


def victim_text(p) -> str:
    if p["victim"] == "LARGEST":
        return ("the live process that holds the largest block, and among those with equally large blocks the one "
                "that was created last")
    return "the live process that was created last among those that hold a block"


def victim_summary(victim: str) -> str:
    return {"LARGEST": "the process with the largest block", "NEWEST": "the newest process that holds a block"}[victim]


def ticks_text(n: int) -> str:
    return "1 tick" if n == 1 else f"{n} ticks"


class OomDef(FeatureDef):
    NAME = "oom"
    TITLE = "Out of memory"
    REQUIRES = ("memory",)
    ADDED = ("When the first process of the memory queue has waited too long, the simulator now kills a process "
             "that holds memory")

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice((3, 4, 5, 6)), "victim": rnd.choice(VICTIMS)}

    def param_changes(self, spec, p, rnd):
        limit = rnd.choice([v for v in LIMITS if v != p["limit"] and abs(v - p["limit"]) <= 2])
        victim = "NEWEST" if p["victim"] == "LARGEST" else "LARGEST"
        return [ParamChange("limit", limit, f"The first process of the memory queue now waits at most "
                                            f"{ticks_text(limit)} before a process is killed, instead of "
                                            f"{ticks_text(p['limit'])}"),
                ParamChange("victim", victim, f"Out of memory now kills {victim_summary(victim)}, instead of "
                                              f"{victim_summary(p['victim'])}")]

    def section(self, spec, p):
        kill = spec.params("kill")
        pending = (" A kill for memory is never pending: a `BLOCKED` victim is killed at once too (see Killing)."
                   if kill and kill["blocked"] == "ON_WAKE" else "")
        swapped = " A swapped-out process holds no block (see Swapping)." if spec.has("swap") else ""
        return "\n\n".join([
            "At the start of every tick t, before the completion step (see Ticks), the simulator checks the memory "
            "queue. Its first process has waited too long when the latest `MEM_WAIT` event of that process was "
            f"written at tick t − {p['limit']} or earlier. While the memory queue is not empty and its first "
            "process has waited too long, the simulator kills a victim to free memory, and then checks again. When "
            "no live process holds a block, the check ends.",
            f"The victim is {victim_text(p)}.{swapped} The simulator writes `OOM <victim>`, then `KILLED <victim>`, "
            "and the victim enters the state `KILLED` at once, in whatever state it is. A `RUNNING` victim leaves its "
            "CPU, and it does not take its next instruction, also when it ended its C instruction in the tick before. "
            "Its finish tick is t. The "
            "clean-up of its termination follows at once (see Termination), so that the processes of the memory "
            f"queue try again to get their blocks, before the simulator checks again.{pending}",
        ])

    def events(self, spec, p):
        return [Event("OOM", "process", "The process was chosen to free memory, and is killed next."),
                Event("KILLED", "process", "The process was killed.")]

    def states(self, spec, p):
        return [("KILLED", "it was killed")]

    def step_notes(self, spec, p):
        limit = spec.params("cpulimit")
        after = (" This comes after the processes that reached the CPU time limit are killed."
                 if limit and limit["check"] == "BEFORE" else "")
        before = " It comes before deadlocks are broken." if spec.has("deadlock") else ""
        return {"START": [f"At every tick, before step 1, processes are killed while the first process of the memory "
                          f"queue has waited too long (see Out of memory).{after}{before}"]}
