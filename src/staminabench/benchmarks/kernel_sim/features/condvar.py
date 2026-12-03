"""Condition variables (see engine/features/condvar.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.mutex import COUNT
from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.inherit import lock_span

NOTIFIES = ("FIFO", "PRIORITY")
PLACES = ("TAIL", "HEAD")
MIN_TIMEOUT, MAX_TIMEOUT = 3, 12


def next_text(p) -> str:
    if p["notify"] == "FIFO":
        return "the first process of its wait queue"
    return ("the most urgent process of its wait queue, and among equally urgent ones the first of them in the wait "
            "queue")


class CondvarDef(FeatureDef):
    NAME = "condvar"
    TITLE = "Condition variables"
    REQUIRES = ("mutex",)
    ADDED = (f"The machine now has {COUNT} condition variables, one for each mutex, on which processes wait and "
             "which they notify with the new instructions K, N and A")

    def sample_params(self, spec, rnd):
        return {"notify": rnd.choice(NOTIFIES), "requeue": rnd.choice(PLACES), "timeout": rnd.randint(4, 10)}

    def param_changes(self, spec, p, rnd):
        notify = "PRIORITY" if p["notify"] == "FIFO" else "FIFO"
        requeue = "HEAD" if p["requeue"] == "TAIL" else "TAIL"
        timeout = rnd.choice([v for v in range(MIN_TIMEOUT, MAX_TIMEOUT + 1)
                              if v != p["timeout"] and abs(v - p["timeout"]) <= 3])
        return [
            ParamChange("notify", notify, f"The next waiter of a condition variable is now "
                                          f"{next_text({'notify': notify})} instead of {next_text(p)}"),
            ParamChange("requeue", requeue, f"A process that leaves the wait queue of a condition variable while its "
                                            f"mutex is held now joins the {requeue.lower()} of the wait queue of the "
                                            f"mutex instead of its {p['requeue'].lower()}"),
            ParamChange("timeout", timeout, f"A process now waits at most {timeout} ticks on a condition variable "
                                            f"instead of {p['timeout']}"),
        ]

    def section(self, spec, p):
        urgency = (" The urgency of a process is that of its effective priority at that moment (see Processes)."
                   if p["notify"] == "PRIORITY" else "")
        return (f"The machine has {COUNT} condition variables, numbered from 1 to {COUNT}. Condition variable c goes "
                "with mutex c (see Mutexes). A condition variable has a wait queue of processes, in queue order.\n\n"
                f"The next waiter of a condition variable is {next_text(p)}.{urgency} When a process notifies a "
                "waiter, the simulator writes `NOTIFY <process> <waiter>`, and the waiter leaves the wait queue.\n\n"
                f"A process waits on a condition variable for at most {p['timeout']} ticks. When it is still in the "
                f"wait queue at tick t + {p['timeout']}, where t is the tick of the completion step in which it "
                "took its K instruction, it times out in the wakeup step of that tick (see Ticks): the simulator "
                "writes `COND_TIMEOUT <process> <c>`, and the process leaves the wait queue. The processes that time "
                "out at the same tick do so one after another, in the order in which they blocked.\n\n"
                "A process that leaves the wait queue of condition variable c because it is notified or times out "
                "must take mutex c again before its wait ends. When mutex c is free, the process takes it: the "
                "simulator writes `LOCK <process> <c>`, and the wait of the process ends, so that it wakes (see "
                "Processes). When mutex c is held, the process joins the "
                f"{p['requeue'].lower()} of the wait queue of mutex c and stays blocked; its wait ends when it takes "
                "mutex c (see Mutexes).")

    def workload_notes(self, spec, p):
        return [f"In the instructions `K<c>`, `N<c>` and `A<c>`, c is a condition variable number from 1 to {COUNT}."]

    def events(self, spec, p):
        return [Event("NOTIFY", "process, waiter", "The process notified the waiting process."),
                Event("COND_TIMEOUT", "process, condition variable",
                      "The wait of the process on the condition variable timed out.")]

    def block_reasons(self, spec, p):
        return [("COND", "a K instruction")]

    def instructions(self, spec, p):
        return [
            "`K<c>`: wait on condition variable c. When the process holds mutex c, the simulator writes `BLOCK "
            "<process> COND`, the process leaves its CPU and joins the tail of the wait queue of condition variable "
            "c, and then the process releases mutex c: the simulator writes `UNLOCK <process> <c>`, and the mutex "
            "passes to a waiting process or becomes free (see Mutexes). The wait of the process ends when it holds "
            "mutex c again (see Condition variables). When the process does not hold mutex c, the instruction does "
            "nothing.",
            "`N<c>`: notify one waiter. When the wait queue of condition variable c is not empty, the process "
            "notifies the next waiter of c (see Condition variables); when it is empty, nothing happens. The "
            "process goes on, whether or not it holds mutex c.",
            "`A<c>`: notify all waiters. As long as the wait queue of condition variable c is not empty, the "
            "process notifies the next waiter of c (see Condition variables), one waiter after another: each one is "
            "notified, and takes mutex c or joins its wait queue, before the next waiter is chosen. When the wait "
            "queue is empty, nothing happens. The process goes on, whether or not it holds mutex c.",
        ]

    def step_notes(self, spec, p):
        return {"WAKE": ["Then the waits on condition variables that time out at tick t time out (see Condition "
                         "variables)."]}

    def termination(self, spec, p):
        return ["The process leaves the wait queue of a condition variable, if it is in one."]

    def report_lines(self, spec, p):
        return ["A line per condition variable, in ascending order: `COND <c> <waiting>`, where waiting is the "
                "number of processes in its wait queue at the end."]

    def shape_program(self, gen, p, prog, focus):
        for _ in range(2 if focus else 1):
            if not gen.chance(0.85 if focus else 0.4):
                continue
            c = gen.rnd.randint(1, COUNT)
            if gen.chance(0.5):
                prog = self.waiter(gen, prog, c)
            else:
                prog = self.notifier(gen, prog, c)
        return prog

    def waiter(self, gen, prog, c):
        """A K<c> between L<c> and U<c>; the L and U are added when the program has no L<c>. A program with a
        J<c> (trylock) gets none, so that it never reaches L<c> or J<c> while it holds mutex c."""
        if f"J{c}" in prog:
            return prog
        span = lock_span(prog, c)
        if span is not None:
            return gen.insert(prog, gen.rnd.choice(span), f"K{c}")
        i = gen.rnd.choice(gen.c_positions(prog))
        prog = gen.insert(prog, i, f"L{c}")
        j = gen.rnd.choice([k for k in gen.c_positions(prog) if k >= i + 2])
        prog = gen.insert(prog, j, f"K{c}")
        if gen.chance(0.9):
            k = gen.rnd.choice([k for k in gen.c_positions(prog) if k >= j + 2])
            prog = gen.insert(prog, k, f"U{c}")
        return prog

    def notifier(self, gen, prog, c):
        """An N<c> or A<c>, inside the program's hold of mutex c half of the time."""
        op = f"A{c}" if gen.chance(0.35) else f"N{c}"
        span = lock_span(prog, c)
        if span and gen.chance(0.5):
            return gen.insert(prog, gen.rnd.choice(span), op)
        return gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)), op)
