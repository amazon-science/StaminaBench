"""The policy MLFQ (see engine/features/mlfq.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.mlfq import LEVELS
from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange

SLICES = range(1, 13)
BOOSTS = range(6, 31)


def ticks_text(n: int) -> str:
    return "1 tick" if n == 1 else f"{n} ticks"


class MlfqDef(FeatureDef):
    NAME = "mlfq"
    TITLE = "Multilevel feedback queue"
    POLICIES = ("MLFQ",)
    ADDED = "A new scheduling policy, `MLFQ`, a multilevel feedback queue, is added and is now in force"

    def sample_params(self, spec, rnd):
        s0 = rnd.randint(1, 3)
        s1 = s0 + rnd.randint(1, 3)
        return {"slices": (s0, s1, s1 + rnd.randint(1, 4)), "boost": rnd.randint(8, 25)}

    def param_changes(self, spec, p, rnd):
        if spec.policy != "MLFQ":
            return []
        level = rnd.randrange(LEVELS)
        old = p["slices"][level]
        new = rnd.choice([v for v in SLICES if v != old and abs(v - old) <= 2])
        slices = tuple(new if k == level else v for k, v in enumerate(p["slices"]))
        boost = rnd.choice([v for v in BOOSTS if v != p["boost"] and abs(v - p["boost"]) <= 4])
        return [ParamChange("slices", slices, f"The time slice of MLFQ level {level} is now {ticks_text(new)}, "
                                              f"instead of {ticks_text(old)}"),
                ParamChange("boost", boost, f"The MLFQ boost now comes every {boost} ticks, instead of every "
                                            f"{p['boost']} ticks")]

    def section(self, spec, p):
        s = p["slices"]
        b = p["boost"]
        return ("When the scheduling policy is `MLFQ`, every process has a level: 0, 1 or 2. Level 0 is the top "
                f"level. The slice of level 0 is {ticks_text(s[0])}, that of level 1 is {ticks_text(s[1])}, and "
                f"that of level 2 is {ticks_text(s[2])}. A process is at level 0 when it is created.\n\n"
                "When a process expires, it moves down one level as it leaves its CPU, before it enters the ready "
                "queue: from level 0 to level 1, or from level 1 to level 2. A process at level 2 stays there. A "
                "process keeps its level when it blocks, when it is preempted and when it leaves its CPU in any "
                "other way.\n\n"
                f"The level boost: when the scheduling policy is `MLFQ`, at the start of every tick t that is a "
                f"multiple of {b}, from tick {b} on, before the completion step, every process that has not "
                "terminated moves to level 0, in whatever state it is. The level boost changes nothing else: the "
                "queue order and the ticks that a process has run in its time slice stay as they are, and at the next "
                "check of its time slice the slice of level 0 counts. Under any other policy, processes have no "
                "levels, and nothing happens at these ticks.")

    def policy_text(self, spec, p):
        from staminabench.benchmarks.kernel_sim.describe import preemption_text, slice_text
        return ("The scheduling policy is `MLFQ`, a multilevel feedback queue, in which every process has a level "
                "(see Multilevel feedback queue). The policy order puts the processes of level 0 first, then those "
                "of level 1, then those of level 2, and processes of the same level in queue order. "
                + slice_text(spec, "the slice of the level of the process") + " The slice of the level that the "
                "process has at the moment of the check counts, and a process has run a whole time slice when the "
                "number of ticks that it has run in its time slice is at least that slice.\n\n"
                "The policy preempts. In the dispatch step, when no process of the ready queue can be dispatched, "
                "the first process in policy order preempts the running process of the highest level number if its "
                "own level number is lower (see Ticks). Among running processes of the same level, it preempts the "
                "one on the highest-numbered CPU. " + preemption_text(spec))

    def preempts(self, spec):
        return True

    def sliced(self, spec):
        return True

    def uses_core_slice(self, spec):
        return False

    def step_notes(self, spec, p):
        if spec.policy != "MLFQ":
            return {}
        return {"START": ["When the scheduling policy is `MLFQ`, the MLFQ level boost comes first at the ticks of a "
                          "level boost (see Multilevel feedback queue)."]}
