"""Wake boost (see engine/features/wakeboost.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange

LEVELS = range(1, 5)
TICKS = range(1, 6)


def levels_text(n: int) -> str:
    return "1 level" if n == 1 else f"{n} levels"


def ticks_text(n: int) -> str:
    return "1 tick" if n == 1 else f"{n} ticks"


class WakeboostDef(FeatureDef):
    NAME = "wakeboost"
    TITLE = "Wake boost"
    ADDED = "A process that wakes now gets a wake boost, which raises its effective priority for a while"

    def sample_params(self, spec, rnd):
        return {"levels": rnd.choice(LEVELS[:-1]), "ticks": rnd.choice(TICKS[:-1])}

    def param_changes(self, spec, p, rnd):
        levels = rnd.choice([v for v in LEVELS if abs(v - p["levels"]) == 1])
        ticks = rnd.choice([v for v in TICKS if abs(v - p["ticks"]) == 1])
        return [ParamChange("levels", levels, f"A wake boost now raises the effective priority by "
                                              f"{levels_text(levels)}, instead of {levels_text(p['levels'])}"),
                ParamChange("ticks", ticks, f"A wake boost now lasts for {ticks_text(ticks)} of running, instead of "
                                            f"{ticks_text(p['ticks'])}")]

    def section(self, spec, p):
        n = p["ticks"]
        return (f"When a process wakes, that is when the simulator writes `WAKE` for it, it gets a wake boost of {n} "
                f"{'tick' if n == 1 else 'ticks'}, which raises its effective priority (see Processes). The boost "
                "counts the ticks that the process runs: after the run step, every process that ran for tick t "
                "and has a boost has one tick of it fewer left, and when no tick is left, the boost ends. During "
                "the run step itself, the boost of a process is the one it had at the start of the step.\n\n"
                "The boost also ends when the process blocks, that is when the simulator writes `BLOCK` for it, "
                "and when it terminates. Nothing else ends it: a process keeps its boost while it waits in the "
                "ready queue, when it is preempted and in every other state, until it has run its ticks.")

    def priority_rule(self, spec, p):
        return (f"A wake boost raises it by {levels_text(p['levels'])} while the process has one (see Wake boost).")

    def step_notes(self, spec, p):
        return {"RUN": ["Then the wake boosts of the processes that ran count the tick (see Wake boost)."]}
