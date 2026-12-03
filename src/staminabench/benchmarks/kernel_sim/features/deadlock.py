"""Deadlock detection (see engine/features/deadlock.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.mutex import COUNT
from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

PERIODS = range(2, 9)
VICTIMS = ("NEWEST", "LEAST_URGENT")


def victim_text(p) -> str:
    if p["victim"] == "NEWEST":
        return "the process of the deadlock that was created last"
    return ("the least urgent process of the deadlock, by its effective priority at that moment, and among equally "
            "urgent ones the one that was created last")


def every_text(n: int) -> str:
    return f"every {n} ticks"


class DeadlockDef(FeatureDef):
    NAME = "deadlock"
    TITLE = "Deadlock detection"
    REQUIRES = ("mutex",)
    ADDED = ("The simulator now detects deadlocks of processes that wait for mutexes and breaks them by killing a "
             "process")

    def sample_params(self, spec, rnd):
        return {"period": rnd.choice(PERIODS), "victim": rnd.choice(VICTIMS)}

    def param_changes(self, spec, p, rnd):
        period = rnd.choice([v for v in PERIODS if v != p["period"] and abs(v - p["period"]) <= 3])
        victim = "LEAST_URGENT" if p["victim"] == "NEWEST" else "NEWEST"
        return [ParamChange("period", period, f"Deadlocks are now broken {every_text(period)} instead of "
                                              f"{every_text(p['period'])}"),
                ParamChange("victim", victim, f"A deadlock is now broken by killing {victim_text({'victim': victim})}, "
                                              f"instead of {victim_text(p)}")]

    def section(self, spec, p):
        return ("A process waits for a mutex while it is in the wait queue of that mutex. A deadlock is a group of "
                "two or more processes p1, p2, …, pk in which p1 waits for a mutex that p2 holds, p2 waits for a "
                "mutex that p3 holds, and so on, and pk waits for a mutex that p1 holds. A process waits for at most "
                "one mutex, so it is in at most one deadlock.\n\n"
                f"At the start of every tick that is a multiple of {p['period']}, before the completion step (see "
                "Ticks), the simulator breaks the deadlocks, one after another. As long as there is a deadlock, it "
                "takes the deadlock that holds the earliest-created process of all the processes in deadlocks, and "
                "it kills the victim of that deadlock: it writes `DEADLOCK <victim>`, then `KILLED <victim>`, and the "
                "victim leaves its wait and enters the state `KILLED`. Its finish tick is the tick of the kill. The "
                "clean-up of its termination follows at once (see Termination), before the simulator looks for the "
                "next deadlock.\n\n"
                f"The victim is {victim_text(p)}.")

    def events(self, spec, p):
        return [Event("DEADLOCK", "process", "The process was chosen to break a deadlock, and is killed next."),
                Event("KILLED", "process", "The process was killed.")]

    def states(self, spec, p):
        return [("KILLED", "it was killed")]

    def step_notes(self, spec, p):
        limit = spec.params("cpulimit")
        after = (" This comes after the processes that reached the CPU time limit are killed."
                 if limit and limit["check"] == "BEFORE" else "")
        return {"START": [f"At every tick that is a multiple of {p['period']}, before step 1, deadlocks are broken "
                          f"(see Deadlock detection).{after}"]}

    def shape_program(self, gen, p, prog, focus):
        """Two nested locks, in a random order, so that processes that lock in opposite orders can deadlock."""
        if not gen.chance(0.8 if focus else 0.25):
            return prog
        locked = {int(op[1:]) for op in prog if op[0] in "LJ"}  # J: trylock
        free = [m for m in range(1, COUNT + 1) if m not in locked]
        if len(free) < 2:
            return prog
        a, b = gen.rnd.sample(free, 2)
        i = gen.rnd.choice(gen.c_positions(prog))
        prog = gen.insert(prog, i, f"L{a}")
        j = gen.rnd.choice([k for k in gen.c_positions(prog) if k >= i + 2])
        prog = gen.insert(prog, j, f"L{b}")
        if gen.chance(0.8):
            k = gen.rnd.choice([k for k in gen.c_positions(prog) if k >= j + 2])
            prog = gen.insert(prog, k, f"U{b}")
            if gen.chance(0.8):
                prog = gen.insert(prog, k + 2, f"U{a}")
        return prog
