"""Fork (see engine/features/fork.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.orphans import adopts

QUEUES = ("HEAD", "TAIL")
PRIOS = ("SAME", "LOWER")


def prio_text(spec, p) -> str:
    if p["child_prio"] == "SAME":
        return "the priority of the process"
    if spec.urgent == "HIGH":
        return ("the priority of the process made one level less urgent: the priority number of the process minus 1, "
                "or 1 when that number is 1")
    return ("the priority of the process made one level less urgent: the priority number of the process plus 1, or 9 "
            "when that number is 9")


def parent_text(spec) -> str:
    """With orphans: what the parent of a process is."""
    if not spec.has("orphans"):
        return ""
    text = (" The process whose F instruction created a child is the parent of the child. A process that a SPAWN "
            "command created has no parent.")
    if adopts(spec):
        text += " A process gets a new parent, or none, when its parent terminates (see Orphans)."
    return text


class ForkDef(FeatureDef):
    NAME = "fork"
    TITLE = "Child processes"
    ADDED = "Processes can now create child processes with the new instruction F"

    def sample_params(self, spec, rnd):
        return {"child_queue": rnd.choice(QUEUES), "child_prio": rnd.choice(PRIOS)}

    def param_changes(self, spec, p, rnd):
        queue = "TAIL" if p["child_queue"] == "HEAD" else "HEAD"
        prio = "LOWER" if p["child_prio"] == "SAME" else "SAME"
        return [ParamChange("child_queue", queue, f"A new child process now enters the ready queue at its "
                                                  f"{queue.lower()} instead of its {p['child_queue'].lower()}"),
                ParamChange("child_prio", prio, "A new child process now gets a priority one level less urgent than "
                                                "the priority of its parent, instead of the same priority"
                            if prio == "LOWER" else "A new child process now gets the priority of its parent, instead "
                                                    "of a priority one level less urgent")]

    def section(self, spec, p):
        return ("An F instruction creates a child process. The name of the child is the name of the process "
                "followed by a dot and the number of children that the process has created so far, this one "
                "included: the first child of `kor` is `kor.1`, its second child is `kor.2`, and the first child of "
                f"`kor.1` is `kor.1.1`. The child gets {prio_text(spec, p)}, the priority from its creation or a later "
                "change and not its effective priority. Its program is the rest of the program of the process, from "
                "the C instruction after the F instruction on; the child starts with that C instruction, with none "
                "of it run yet. The child takes over nothing else from the process unless a section says so."
                + parent_text(spec) + "\n\n"
                "The simulator writes `FORK <process> <child>`, and the child enters the ready queue at its "
                f"{p['child_queue'].lower()}. "
                + ("Then the process that created it blocks until its wait for the child ends (see Blocking fork), and "
                   "then it goes on with its own program." if spec.has("vfork") else
                   "The process that created it goes on with its own program."))

    def workload_notes(self, spec, p):
        return ["The processes that F instructions create have names with dots (see Child processes); no SPAWN "
                "command uses such a name."]

    def events(self, spec, p):
        return [Event("FORK", "process, child", "The process created the child process.")]

    def instructions(self, spec, p):
        if spec.has("vfork"):
            return ["`F`: fork. The process creates a child process (see Child processes) and blocks until its wait "
                    "for the child ends (see Blocking fork)."]
        return ["`F`: fork. The process creates a child process (see Child processes) and goes on."]

    def ready_entries(self, spec, p):
        return ["when an F instruction creates it"]

    def head_entries(self, spec, p):
        return ["a child that an F instruction creates"] if p["child_queue"] == "HEAD" else []

    def proc_fields(self, spec, p):
        if adopts(spec):
            return ["parent is the name of the parent of the process at the end, or `-` when it has none then (see "
                    "Child processes)"]
        return ["parent is the name of the process whose F instruction created the process, or `-` for a process "
                "that a SPAWN command created"]

    def shape_program(self, gen, p, prog, focus):
        for _ in range(2):
            if gen.chance(0.7 if focus else 0.25):
                prog = gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)[:-1] or [0]), "F")
        return prog
