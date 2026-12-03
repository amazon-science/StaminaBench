"""Orphans (see engine/features/orphans.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

MODES = ("KILL", "ADOPT")


def adopts(spec) -> bool:
    """Whether a process can get a new parent: orphans is on and adopts the children of a terminated process."""
    return spec.has("orphans") and spec.param("orphans", "mode") == "ADOPT"


def wait_text(spec) -> str:
    """With wait and ADOPT: how the adoption meets the waits of W instructions, for the wait rule in force."""
    if not spec.has("wait"):
        return ""
    w = spec.params("wait")
    text = (" The adoption comes after the waits of W instructions are checked in the clean-up of the same "
            "termination (see Termination): at that check, the live children of the process that terminated are "
            "still its children.")
    if w["wait_for"] == "ANY":
        text += (" The process that terminated is itself a child of the new parent, so its termination ends the "
                 "wait of a W instruction of the new parent, whatever its children are.")
    elif w["scope"] == "CHILDREN":
        text += (" So they do not count yet for a W instruction of the new parent, which waits for its own children: "
                 "the termination ends that wait when no other child of the new parent is live.")
    else:
        text += (" So they still count for the ancestors of that process as their descendants through it, and the "
                 "termination does not end the wait of a W instruction of the new parent while one of these "
                 "children is live.")
    return text + " From then on, the adopted children count for the W instructions of their new parent (see " \
                  "Waiting for children)."


class OrphansDef(FeatureDef):
    NAME = "orphans"
    TITLE = "Orphans"
    REQUIRES = ("fork",)
    ADDED = "When a process terminates, its live child processes are now killed or get a new parent"

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        if p["mode"] == "KILL":
            return [ParamChange("mode", "ADOPT", "The live children of a process that terminates now get its parent "
                                                 "as their parent, instead of being killed")]
        return [ParamChange("mode", "KILL", "The live children of a process that terminates are now killed, instead "
                                            "of getting its parent as their parent")]

    def section(self, spec, p):
        head = ("The children of a process are the processes whose parent it is (see Child processes). A child is "
                "live while it has not terminated, in whatever state it is.")
        if p["mode"] == "ADOPT":
            return "\n\n".join([
                head,
                "When a process terminates, by exit or by a kill, each of its live children gets a new parent, one "
                "after another, in the order in which they were created: the parent of the process that "
                "terminated, or no parent when that process has none. For each child, the simulator writes "
                "`REPARENT <child> <parent>`, with the name of the new parent, or `-` when the child has no parent "
                "now. This happens in the last step of the clean-up of the termination, after all its other steps "
                "(see Termination). Nothing else changes for the child, in whatever state it is. A process that has "
                "terminated keeps its parent.",
                "From then on, the new parent is the parent of the child for every rule. A process can so have more "
                f"children than its F instructions created, and a process can lose its parent.{wait_text(spec)}",
            ])
        kill = spec.params("kill")
        pending = (" A child whose kill is pending (see Killing) is killed at once all the same."
                   if kill and kill["blocked"] == "ON_WAKE" else "")
        memory = ("\n\n" + "So the process that terminated frees its own block of memory, and the processes of the "
                  "memory queue try again, before its first child is killed. Then the clean-up of each killed child "
                  "frees the block of that child, and the processes of the memory queue try again then (see Memory)."
                  if spec.has("memory") else "")
        cpulimit = (" When the CPU time limit kills processes one CPU after another (see CPU time limit), a process "
                    "that the clean-up of an earlier kill has already killed is skipped: the simulator writes no "
                    "`LIMIT` for it." if spec.has("cpulimit") and spec.cpus > 1 else "")
        return (f"{head}\n\n"
                "When a process terminates, by exit or by a kill, its live children are killed, one after another, "
                "in the order in which they were created. This happens in the last step of the clean-up of the "
                "termination, after all its other steps (see Termination). To kill a child, the simulator writes "
                "`KILLED <child>`, and the child leaves its CPU when it is `RUNNING`, the ready queue when it is "
                "`READY`, or its wait when it is `BLOCKED`, and "
                f"enters the state `KILLED`. Its finish tick is the tick of the kill.{pending} The clean-up of the "
                "termination of the child follows at once, all of it, before the next child is taken. A child that "
                "has terminated when its turn comes, because something earlier in the clean-up terminated it, is "
                f"skipped.{cpulimit}\n\n"
                "The clean-up of a killed child kills the live children of that child, so the kills go depth first: "
                "the live descendants of the first child are all killed before the second child. For example, when "
                "`kor` exits while its children `kor.1` and `kor.2` and the child `kor.1.1` of `kor.1` are live, the "
                "simulator writes `EXIT kor`, `KILLED kor.1`, `KILLED kor.1.1` and `KILLED kor.2` in this order, "
                "with the other events of their clean-ups in between, by the order of the Termination section."
                f"{memory}")

    def events(self, spec, p):
        if p["mode"] == "ADOPT":
            return [Event("REPARENT", "child, parent", "The parent of the child terminated, and the child got a new "
                                                       "parent, or no parent (`-`).")]
        return [Event("KILLED", "process", "The process was killed.")]

    def states(self, spec, p):
        return [("KILLED", "it was killed")] if p["mode"] == "KILL" else []

    def step_notes(self, spec, p):
        if p["mode"] == "ADOPT":
            return {}
        when = "at the start of the tick" + (" or earlier in this step" if spec.cpus > 1 else "")
        return {"COMPLETION": ["When the process that a CPU ran during tick t−1 has been killed before this step "
                               f"handles that CPU, {when} (see Orphans), the CPU is not handled: the process takes no "
                               "instruction and does not expire."]}

    def termination(self, spec, p):
        if p["mode"] == "ADOPT":
            return ["The live children of the process get its parent as their parent, or no parent, in creation "
                    "order, each with a `REPARENT` event (see Orphans)."]
        return ["The live children of the process are killed, in creation order, each with all of the clean-up of "
                "its termination before the next one is taken (see Orphans)."]

    def shape_program(self, gen, p, prog, focus):
        if not focus:
            return prog
        for _ in range(2):
            if gen.chance(0.7):
                positions = gen.c_positions(prog)[:-1] or [0]
                prog = gen.insert(prog, gen.rnd.choice(positions[:2]), "F")
        return prog
