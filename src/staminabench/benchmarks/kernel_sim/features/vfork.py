"""Blocking fork (see engine/features/vfork.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange

UNTILS = ("TERMINATE", "FIRST")


def not_ready(spec) -> str:
    """The sentence on a new child that does not enter the ready queue at once, or ''."""
    why = (["waits for memory"] if spec.has("memory") else []) + (["is held"] if spec.has("maxprocs") else [])
    if not why:
        return ""
    return (" When the child has not entered the ready queue then, because it " + " or ".join(why) + ", the parent "
            "does not block: it goes on with its program, and nothing of this section happens for that child.")


class VforkDef(FeatureDef):
    NAME = "vfork"
    TITLE = "Blocking fork"
    REQUIRES = ("fork",)
    ADDED = "A process whose F instruction creates a child now blocks and waits for the child"

    def sample_params(self, spec, rnd):
        return {"until": rnd.choice(UNTILS)}

    def param_changes(self, spec, p, rnd):
        if p["until"] == "TERMINATE":
            return [ParamChange("until", "FIRST", "The wait of a process at its F instruction now ends when the child "
                                                  "has ended its first C instruction, instead of when the child "
                                                  "terminates")]
        return [ParamChange("until", "TERMINATE", "The wait of a process at its F instruction now ends only when the "
                                                  "child terminates, instead of when the child has ended its first C "
                                                  "instruction")]

    def section(self, spec, p):
        start = ("When an F instruction creates a child (see Child processes), the process that created it, the "
                 "parent, waits for that child. Right after the `FORK` event, when the child has entered the "
                 "ready queue, the parent blocks: the simulator writes `BLOCK <parent> VFORK`, and the parent leaves "
                 "its CPU" + (", so that it does not expire in that completion step" if spec.sliced() else "")
                 + f".{not_ready(spec)} Only this child "
                 "counts for the wait, not the other children of the parent.")
        if p["until"] == "TERMINATE":
            ends = ("The wait ends when the child terminates, by exit or by a kill, in whatever state the child is "
                    "then. It ends in the clean-up of that termination (see Termination), so that the parent wakes "
                    "(see Processes). Nothing else ends the wait.")
        else:
            ends = ("The wait ends when the child has ended its first C instruction, the C instruction that it "
                    "starts with. When the child runs the last tick of that instruction in tick t−1, the wait ends "
                    "in the wakeups step of tick t, at the place that the Ticks section gives, after the child took "
                    "its next instruction in the completion step of tick t. When the child terminates while the "
                    "parent still waits for it, by exit or by a kill, in whatever state the child is then, the wait "
                    "ends in the clean-up of that termination instead (see Termination). This is also the case of a "
                    "child that exits in the completion step of tick t because its first C instruction was the last "
                    "instruction of its program. Either way the parent wakes (see Processes). Nothing else ends the "
                    "wait.")
        states = ["is ready", "runs", "is blocked"] + (["is stopped"] if spec.has("stop") else [])
        waits = ", ".join(states[:-1]) + " or " + states[-1]
        return (f"{start}\n\n{ends} The parent waits on while the child {waits}. When the parent wakes, it goes on "
                "with the C instruction after the F instruction. When the parent itself terminates while it waits, "
                "by a kill, its wait ends with it, and nothing more of this section happens for that wait.")

    def block_reasons(self, spec, p):
        return [("VFORK", "an F instruction")]

    def step_notes(self, spec, p):
        if p["until"] == "TERMINATE":
            return {}
        return {"WAKE": ["Then the parents that still wait for a child that ended its first C instruction during "
                         "tick t−1 wake, in the order in which they blocked (see Blocking fork)."]}

    def termination(self, spec, p):
        return ["When a parent still waits for the process (see Blocking fork), its wait ends, and the parent wakes "
                "(see Processes), with everything that its wakeup causes."]

    def shape_program(self, gen, p, prog, focus):
        if focus and "F" not in prog and gen.chance(0.8):
            prog = gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)[:-1] or [0]), "F")
        return prog
