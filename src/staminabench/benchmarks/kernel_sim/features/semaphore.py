"""Semaphores (see engine/features/semaphore.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.semaphore import COUNT
from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

WAKES = ("FIFO", "PRIORITY")
MIN_COUNT, MAX_COUNT = 1, 3


def next_text(p) -> str:
    if p["wake"] == "FIFO":
        return "the first process of its wait queue"
    return ("the most urgent process of its wait queue, and among equally urgent ones the first of them in the wait "
            "queue")


class SemaphoreDef(FeatureDef):
    NAME = "semaphore"
    TITLE = "Semaphores"
    ADDED = (f"The machine now has {COUNT} counting semaphores, whose units processes take and give with the new "
             "instructions P and V")

    def sample_params(self, spec, rnd):
        return {"counts": tuple(rnd.randint(MIN_COUNT, MAX_COUNT) for _ in range(COUNT)),
                "wake": rnd.choice(WAKES), "undo": rnd.random() < 0.5}

    def param_changes(self, spec, p, rnd):
        s = rnd.randint(1, COUNT)
        old = p["counts"][s - 1]
        new = rnd.choice([v for v in range(MIN_COUNT, MAX_COUNT + 1) if v != old])
        counts = tuple(new if k == s else c for k, c in enumerate(p["counts"], 1))
        wake = "PRIORITY" if p["wake"] == "FIFO" else "FIFO"
        undo = ("A process that terminates no longer gives back the units it holds" if p["undo"] else
                "A process that terminates now gives back the units it holds")
        return [ParamChange("counts", counts, f"Semaphore {s} now starts with a count of {new} instead of {old}"),
                ParamChange("wake", wake, f"A unit given to a semaphore with waiting processes now goes to "
                                          f"{next_text({'wake': wake})} instead of {next_text(p)}"),
                ParamChange("undo", not p["undo"], undo)]

    def section(self, spec, p):
        counts = p["counts"]
        starts = f"the counts of semaphores 1, 2 and 3 are {counts[0]}, {counts[1]} and {counts[2]}"
        urgency = (" The urgency of a process is that of its effective priority at that moment (see Processes)."
                   if p["wake"] == "PRIORITY" else "")
        return (f"The machine has {COUNT} semaphores, numbered from 1 to {COUNT}. A semaphore has a count of free "
                f"units and a wait queue of processes, in queue order. At the start of the simulation, {starts}. A "
                "process holds the units that it took and has not given back (see Instructions), and it can hold "
                "several units of one or more semaphores at once.\n\n"
                "When a process gives a unit to a semaphore, the simulator writes `SEM_UP <process> <semaphore>`. "
                f"Then, when the wait queue of the semaphore is not empty, {next_text(p)} takes the unit at once: "
                "that process leaves the wait queue and holds the unit, the simulator writes `SEM_DOWN <process> "
                "<semaphore>` for it, and its wait ends, so that it wakes (see Processes). The count does not "
                f"change.{urgency} When the wait queue is empty, the count of the semaphore grows by 1.")

    def workload_notes(self, spec, p):
        return [f"In the instructions `P<s>` and `V<s>`, s is a semaphore number from 1 to {COUNT}."]

    def events(self, spec, p):
        return [Event("SEM_DOWN", "process, semaphore", "The process took a unit of the semaphore."),
                Event("SEM_UP", "process, semaphore", "The process gave a unit to the semaphore.")]

    def block_reasons(self, spec, p):
        return [("SEM", "a P instruction")]

    def instructions(self, spec, p):
        return [
            "`P<s>`: take a unit of semaphore s. When the count of s is above 0, the count drops by 1 and the "
            "process takes the unit: the simulator writes `SEM_DOWN <process> <s>`, and the process goes on. When "
            "the count is 0, the process blocks: the simulator writes `BLOCK <process> SEM`, and the process leaves "
            "its CPU and joins the tail of the wait queue of s. Its wait ends when it takes a unit (see Semaphores).",
            "`V<s>`: give a unit to semaphore s. When the process holds a unit of s, it holds one unit fewer. The "
            "process gives a unit to s (see Semaphores) whether or not it held one, and goes on.",
        ]

    def termination(self, spec, p):
        if not p["undo"]:
            return ["The process leaves the wait queue of a semaphore, if it is in one. The units that it holds are "
                    "not given back."]
        return ["The process leaves the wait queue of a semaphore, if it is in one. Then it gives back every unit "
                "that it holds, in ascending order of semaphore number and one unit after another: each unit is "
                "given to its semaphore (see Semaphores)."]

    def report_lines(self, spec, p):
        return ["A line per semaphore, in ascending order: `SEM <s> <count> <waiting>`, where count is the count of "
                "the semaphore at the end and waiting is the list of the names of the processes in its wait queue at "
                "the end, in queue order and separated by commas without spaces, or `-` when the wait queue is "
                "empty."]

    def shape_program(self, gen, p, prog, focus):
        for _ in range(2 if focus else 1):
            if not gen.chance(0.85 if focus else 0.4):
                continue
            unused = [s for s in range(1, COUNT + 1) if f"P{s}" not in prog and f"V{s}" not in prog]
            if not unused:
                break
            s = gen.rnd.choice(unused)
            kind = gen.rnd.random()
            i = gen.rnd.choice(gen.c_positions(prog))
            if kind < 0.1:
                prog = gen.insert(prog, i, f"V{s}")
                continue
            prog = gen.insert(prog, i, f"P{s}")
            if kind < 0.2:
                continue
            j = gen.rnd.choice([k for k in gen.c_positions(prog) if k >= i + 2])
            prog = gen.insert(prog, j, f"V{s}")
        return prog
