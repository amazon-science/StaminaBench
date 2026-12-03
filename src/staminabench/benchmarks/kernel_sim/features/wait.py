"""Waiting for children (see engine/features/wait.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.orphans import adopts

WAIT_FORS = ("ALL", "ANY")
SCOPES = ("CHILDREN", "DESCENDANTS")


def kin(p) -> str:
    """The word for the processes that a W instruction waits for."""
    return "children" if p["scope"] == "CHILDREN" else "descendants"


def kin_one(p) -> str:
    return "child" if p["scope"] == "CHILDREN" else "descendant"


class WaitDef(FeatureDef):
    NAME = "wait"
    TITLE = "Waiting for children"
    REQUIRES = ("fork",)
    ADDED = "Processes can now wait for their child processes with the new instruction W"

    def sample_params(self, spec, rnd):
        return {"wait_for": rnd.choice(WAIT_FORS), "scope": rnd.choice(SCOPES)}

    def param_changes(self, spec, p, rnd):
        wait_for = "ANY" if p["wait_for"] == "ALL" else "ALL"
        scope = "DESCENDANTS" if p["scope"] == "CHILDREN" else "CHILDREN"
        if wait_for == "ANY":
            summary = (f"A W instruction now waits until one of the {kin(p)} of the process terminates, instead of "
                       "all of them")
        else:
            summary = (f"A W instruction now waits until all {kin(p)} of the process have terminated, instead of "
                       "one of them")
        scope_summary = ("A W instruction now waits for all descendants of the process, not only for its children"
                         if scope == "DESCENDANTS" else
                         "A W instruction now waits only for the children of the process, not for all its descendants")
        return [ParamChange("wait_for", wait_for, summary), ParamChange("scope", scope, scope_summary)]

    def section(self, spec, p):
        if p["scope"] == "CHILDREN" and adopts(spec):
            who = ("A W instruction waits for the children of the process, the processes whose parent it is: those "
                   "that its F instructions created and those that it adopted (see Orphans). The children of its "
                   "children do not count. A child that it adopts while it waits counts as well.")
        elif p["scope"] == "CHILDREN":
            who = ("A W instruction waits for the children of the process, the processes that its F instructions "
                   "created. The children of its children do not count.")
        elif adopts(spec):
            who = ("A W instruction waits for the descendants of the process: its children, the processes whose "
                   "parent it is (see Child processes), the children of its children, and so on. A descendant that "
                   "is created while the process waits counts as well.")
        else:
            who = ("A W instruction waits for the descendants of the process: its children, the processes that its "
                   "F instructions created, the children of its children, and so on. A descendant that is created "
                   "while the process waits counts as well.")
        if p["wait_for"] == "ALL":
            ends = (f"Its wait ends when a {kin_one(p)} of the process terminates and no other {kin_one(p)} of it "
                    "is live.")
        else:
            ends = (f"Its wait ends when any one of the {kin(p)} of the process terminates. A {kin_one(p)} that "
                    "terminated before the process took the W instruction does not end the wait.")
        return (f"{who} A {kin_one(p)} is live while it has not terminated, in whatever state it is.\n\n"
                f"When a process takes a W instruction and none of its {kin(p)} is live, because it has none or all "
                "of them have terminated, the instruction does nothing, and the process goes on. Otherwise the "
                "process blocks: the simulator writes `BLOCK <process> WAIT`, and the process leaves its CPU. "
                f"{ends} The wait ends in the clean-up of that termination (see Termination), so that the process "
                "wakes (see Processes).")

    def block_reasons(self, spec, p):
        return [("WAIT", "a W instruction")]

    def instructions(self, spec, p):
        return ["`W`: wait for children. The process blocks until child processes terminate, or goes on at once "
                "(see Waiting for children)."]

    def termination(self, spec, p):
        if p["scope"] == "CHILDREN" and adopts(spec):
            return ["When the parent of the process (see Child processes) is blocked on a W instruction and this "
                    "termination ends its wait (see Waiting for children), the parent wakes (see Processes)."]
        if p["scope"] == "CHILDREN":
            return ["When the parent of the process, the process whose F instruction created it, is blocked on a W "
                    "instruction and this termination ends its wait (see Waiting for children), the parent wakes "
                    "(see Processes)."]
        return ["The ancestors of the process, its parent, the parent of its parent and so on, are taken in this "
                "order. Each one that is blocked on a W instruction when it is taken, and whose wait this "
                "termination ends (see Waiting for children), wakes (see Processes), with everything that its "
                "wakeup causes, before the next one is taken."]

    def shape_program(self, gen, p, prog, focus):
        if not gen.chance(0.85 if focus else 0.35):
            return prog
        if focus and gen.chance(0.5):
            prog = gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)[:-1] or [0]), "F")
        forks = [i for i, op in enumerate(prog) if op == "F"]
        after = [i for i in gen.c_positions(prog) if forks and i > forks[-1]] if gen.chance(0.85) else []
        return gen.insert(prog, gen.rnd.choice(after or gen.c_positions(prog)), "W")
