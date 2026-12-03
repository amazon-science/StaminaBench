"""Priority inheritance (see engine/features/inherit.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.mutex import COUNT
from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange

REACHES = ("DIRECT", "CHAIN")
MODES = ("MOST", "LEVELS")


def holding_states(spec) -> str:
    """The states in which a process can hold a mutex: a stopped process keeps its mutexes, and so does a swapped-out
    process that waits for memory again."""
    from staminabench.benchmarks.kernel_sim.describe import and_list
    states = ["READY", "RUNNING", "BLOCKED"] + (["STOPPED"] if spec.has("stop") else []) + (
        ["MEMWAIT"] if spec.has("swap") else [])
    return and_list([f"`{s}`" for s in states])


def reach_text(p) -> str:
    if p["reach"] == "DIRECT":
        return "only from the processes in the wait queues of the mutexes it holds"
    return "also through chains of holders"


def mode_text(mode: str) -> str:
    if mode == "MOST":
        return "the most urgent of its priority and the priorities of the processes that wait for it"
    return "its priority raised by one level for each process that waits for it"


def lock_span(prog, m):
    """The C positions of `prog` between its L<m> and its U<m> (or its end), or None without an L<m>."""
    if f"L{m}" not in prog:
        return None
    lo = prog.index(f"L{m}")
    hi = prog.index(f"U{m}") if f"U{m}" in prog else len(prog)
    return [k for k, op in enumerate(prog) if op.startswith("C") and lo < k < hi]


class InheritDef(FeatureDef):
    NAME = "inherit"
    TITLE = "Priority inheritance"
    REQUIRES = ("mutex",)
    ADDED = "A process that holds a mutex now inherits the priorities of the processes that wait for it"

    def sample_params(self, spec, rnd):
        return {"reach": rnd.choice(REACHES), "mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        new = "CHAIN" if p["reach"] == "DIRECT" else "DIRECT"
        mode = "LEVELS" if p["mode"] == "MOST" else "MOST"
        return [ParamChange("reach", new, f"A process that holds a mutex now inherits priorities "
                                          f"{reach_text({'reach': new})}, instead of {reach_text(p)}"),
                ParamChange("mode", mode, f"A process for which other processes wait now gets {mode_text(mode)}, "
                                          f"instead of {mode_text(p['mode'])}")]

    def section(self, spec, p):
        if p["reach"] == "DIRECT":
            waiting = ("The processes that wait for a process are the processes in the wait queues of the mutexes "
                       "that it holds (see Mutexes). Only these count: a process that waits for one of them does "
                       "not wait for the process.")
        else:
            waiting = ("The processes that wait for a process are the processes in the wait queues of the mutexes "
                       "that it holds (see Mutexes), and, in turn, the processes that wait for each of these "
                       "processes, and so on, along chains of holders of any length. For example, when kor holds "
                       "mutex 1, lam waits for mutex 1 and holds mutex 2, and nim waits for mutex 2, then lam and "
                       "nim wait for kor. Every process counts once, even when several chains reach it, and the "
                       "process itself never counts, even when a chain leads back to it.")
        if p["mode"] == "MOST":
            rule = ("By the inheritance rule of the effective priority (see Processes), a process for which other "
                    "processes wait gets the most urgent of its priority and the priorities of the processes that "
                    "wait for it. These are the priorities that they got at their creation or by a later change, not "
                    "their effective priorities.")
        else:
            rule = ("By the inheritance rule of the effective priority (see Processes), a process for which other "
                    "processes wait gets its priority raised by k levels, where k is the number of processes that "
                    "wait for it. The priorities of the processes that wait do not matter.")
        return (f"{waiting}\n\n{rule} A process for which no process waits keeps its priority by this rule.\n\n"
                "The effective priority follows the mutexes at every moment: whenever the simulator compares "
                "processes by urgency or puts them in policy order, it uses the holders and the wait queues of the "
                "mutexes of that moment. A process inherits in every state in which it can hold a mutex: "
                f"{holding_states(spec)}.")

    def priority_rule(self, spec, p):
        return (f"Inheritance: a process for which other processes wait gets {mode_text(p['mode'])} (see Priority "
                "inheritance).")

    def shape_program(self, gen, p, prog, focus):
        """In focus, a program takes two mutexes of adjacent numbers, the second one soon after the first one and
        inside its hold, so that chains of holders form. The inner mutex has the larger number, so that nested locks
        do not deadlock. A program that already locks a mutex nests the second lock inside that one."""
        if not focus or not gen.chance(0.9):
            return prog
        held = [m for m in range(1, COUNT + 1) if f"L{m}" in prog]
        if not held:
            m = gen.rnd.randint(1, COUNT - 1)
            prog = gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)[:2]), f"L{m}")
            if gen.chance(0.9):
                prog = gen.insert(prog, gen.c_positions(prog)[-1], f"U{m}")
            held = [m]
        pairs = [(m, m + 1) for m in held if m < COUNT and f"L{m + 1}" not in prog]
        if not pairs:
            return prog
        m, inner = gen.rnd.choice(pairs)
        i = lock_span(prog, m)[0]
        prog = gen.insert(prog, i, f"L{inner}")
        if gen.chance(0.8):
            j = gen.rnd.choice([k for k in gen.c_positions(prog) if k >= i + 2])
            prog = gen.insert(prog, j, f"U{inner}")
        return prog
