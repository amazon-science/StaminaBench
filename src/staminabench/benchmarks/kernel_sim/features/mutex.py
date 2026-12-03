"""Mutexes (see engine/features/mutex.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.mutex import COUNT
from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

HANDOFFS = ("FIFO", "PRIORITY")


def next_holder_text(p) -> str:
    if p["handoff"] == "FIFO":
        return "the first process of its wait queue, whatever the urgency of the processes in it"
    return ("the most urgent process of its wait queue, and among equally urgent ones the first of them in the wait "
            "queue")


class MutexDef(FeatureDef):
    NAME = "mutex"
    TITLE = "Mutexes"
    ADDED = f"The machine now has {COUNT} mutexes, which processes lock and unlock with the new instructions L and U"

    def sample_params(self, spec, rnd):
        return {"handoff": rnd.choice(HANDOFFS)}

    def param_changes(self, spec, p, rnd):
        new = "PRIORITY" if p["handoff"] == "FIFO" else "FIFO"
        return [ParamChange("handoff", new, f"A released mutex now passes to {next_holder_text({'handoff': new})}, "
                                            f"instead of {next_holder_text(p)}")]

    def section(self, spec, p):
        return (f"The machine has {COUNT} mutexes, numbered from 1 to {COUNT}. A mutex is free or held by one "
                "process, and it has a wait queue of processes, in queue order. A process that joins the wait queue "
                "of a mutex goes to its tail, unless a section says otherwise, and the first process of a wait queue "
                "is the one at its head. A process can hold several mutexes at once.\n\n"
                f"When a mutex is released and its wait queue is not empty, {next_holder_text(p)}, takes it at once: "
                "that process leaves the wait queue and holds the mutex, the simulator writes `LOCK <process> "
                "<mutex>` for it, and its wait ends, so that it wakes (see Processes)."
                + (" The urgency of a process is that of its effective priority at that moment (see Processes)."
                   if p["handoff"] == "PRIORITY" else "") +
                " When the wait queue of a released mutex is empty, the mutex becomes free.")

    def workload_notes(self, spec, p):
        return [f"In the instructions `L<m>` and `U<m>`, m is a mutex number from 1 to {COUNT}. A process never "
                "reaches `L<m>` while it holds mutex m."]

    def events(self, spec, p):
        return [Event("LOCK", "process, mutex", "The process took the mutex."),
                Event("UNLOCK", "process, mutex", "The process released the mutex.")]

    def block_reasons(self, spec, p):
        return [("MUTEX", "an L instruction")]

    def instructions(self, spec, p):
        return [
            "`L<m>`: lock mutex m. When m is free, the process takes it: the simulator writes `LOCK <process> <m>`, "
            "and the process goes on. When another process holds m, the process blocks: the simulator writes "
            "`BLOCK <process> MUTEX`, and the process leaves its CPU and joins the tail of the wait queue of m. Its "
            "wait ends when it takes m (see Mutexes)"
            + (", or when it times out (see Lock timeouts)." if spec.has("locktimeout") else "."),
            "`U<m>`: unlock mutex m. When the process holds m, the simulator writes `UNLOCK <process> <m>`, m is "
            "released (see Mutexes), and the process goes on. When the process does not hold m, the instruction "
            "does nothing.",
        ]

    def termination(self, spec, p):
        return ["The process leaves the wait queue of a mutex, if it is in one. Then each mutex that it holds is "
                "released, in ascending order of mutex number: for each one, the simulator writes `UNLOCK <process> "
                "<mutex>`, and the mutex passes to a waiting process or becomes free (see Mutexes)."]

    def report_lines(self, spec, p):
        return ["A line per mutex, in ascending order: `MUTEX <m> <holder> <waiting>`, where holder is the process "
                "that holds the mutex at the end, or `-` when it is free, and waiting is the number of processes in "
                "its wait queue at the end."]

    def shape_program(self, gen, p, prog, focus):
        for _ in range(2 if focus else 1):
            if not gen.chance(0.85 if focus else 0.45):
                continue
            held = {int(op[1:]) for op in prog if op.startswith("L")}
            free = [m for m in range(1, COUNT + 1) if m not in held]
            if not free:
                break
            m = gen.rnd.choice(free)
            i = gen.rnd.choice(gen.c_positions(prog))
            prog = gen.insert(prog, i, f"L{m}")
            if gen.chance(0.9):
                j = gen.rnd.choice([k for k in gen.c_positions(prog) if k >= i + 2])
                prog = gen.insert(prog, j, f"U{m}")
        return prog
