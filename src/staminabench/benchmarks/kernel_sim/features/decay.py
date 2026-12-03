"""Priority decay (see engine/features/decay.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.wakeboost import levels_text

EVERIES = range(1, 5)
MAXES = range(1, 5)


def ready_block_text(spec) -> str:
    """The clause on processes that block while READY, which only CPU quotas make happen."""
    return (", also when it blocks while it is `READY`, as when it is throttled (see CPU quotas)"
            if spec.has("quota") else "")


def lengthen(gen, prog, low: int, high: int):
    """`prog` with one of its C instructions longer by `low` to `high` ticks."""
    i = gen.rnd.choice(gen.c_positions(prog))
    return prog[:i] + [f"C{int(prog[i][1:]) + gen.rnd.randint(low, high)}"] + prog[i + 1:]


def per_text(n: int) -> str:
    return "per tick" if n == 1 else f"per {n} ticks"


class DecayDef(FeatureDef):
    NAME = "decay"
    TITLE = "Priority decay"
    ADDED = ("A process that runs now decays: the ticks it has run since it last blocked lower its effective "
             "priority")

    def sample_params(self, spec, rnd):
        return {"every": rnd.choice(EVERIES[:-1]), "max": rnd.choice(MAXES[:-1])}

    def param_changes(self, spec, p, rnd):
        every = rnd.choice([v for v in EVERIES if abs(v - p["every"]) == 1])
        most = rnd.choice([v for v in MAXES if abs(v - p["max"]) == 1])
        return [ParamChange("every", every, f"Decay now lowers the effective priority by one level {per_text(every)} "
                                            f"of decay count, instead of {per_text(p['every'])}"),
                ParamChange("max", most, f"Decay now lowers the effective priority by at most {levels_text(most)}, "
                                         f"instead of {levels_text(p['max'])}")]

    def section(self, spec, p):
        return ("Every process has a decay count, a number of ticks. A process has decay count 0 when it is "
                "created. The decay count counts the ticks that the process runs: after the run step of tick t, "
                "every process that ran for tick t, so that its CPU time grew by 1, adds 1 to its decay count. "
                "During the run step itself, the decay count of a process is the one it had at the start of the "
                "step.\n\n"
                "When a process blocks, that is when the simulator writes `BLOCK` for it, whatever the reason, its "
                f"decay count goes back to 0{ready_block_text(spec)}. Nothing else changes the decay count: a "
                "process keeps it when it expires, when it is preempted, while it waits in the ready queue and in "
                "every other state, until it next blocks. The decay count lowers the effective priority of the "
                "process (see Processes).")

    def priority_rule(self, spec, p):
        return (f"Decay lowers it by ⌊d / {p['every']}⌋ levels, where d is the decay count of the process (see "
                f"Priority decay), but by at most {levels_text(p['max'])}.")

    def step_notes(self, spec, p):
        return {"RUN": ["Then the decay counts of the processes that ran grow (see Priority decay)."]}

    def shape_program(self, gen, p, prog, focus):
        """In focus, one C instruction gets longer, so that a process decays by several levels."""
        return lengthen(gen, prog, 4, 10) if focus and gen.chance(0.7) else prog
