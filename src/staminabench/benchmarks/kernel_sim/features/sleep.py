"""Sleeping (see engine/features/sleep.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange

MODES = ("FOR", "UNTIL")


def end_text(p) -> str:
    if p["mode"] == "FOR":
        return "t + n"
    return "(⌊t / n⌋ + 1) × n, the smallest multiple of n that is greater than t"


class SleepDef(FeatureDef):
    NAME = "sleep"
    TITLE = "Sleeping"
    ADDED = "Processes can now sleep with the new instruction S"

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        if p["mode"] == "FOR":
            return [ParamChange("mode", "UNTIL", "The sleep of an `S<n>` instruction now ends at the next multiple "
                                                 "of n ticks, instead of n ticks after it began")]
        return [ParamChange("mode", "FOR", "The sleep of an `S<n>` instruction now ends n ticks after it began, "
                                           "instead of at the next multiple of n ticks")]

    def section(self, spec, p):
        return ("A process that takes an `S<n>` instruction in the completion step of tick t sleeps: the simulator "
                "writes `BLOCK <process> SLEEP`, and the process leaves its CPU. Its wait ends at tick "
                f"{end_text(p)}. A sleep is not I/O: rules about I instructions and I/O do not apply to it.")

    def block_reasons(self, spec, p):
        return [("SLEEP", "an S instruction")]

    def instructions(self, spec, p):
        return ["`S<n>`: sleep, n ≥ 1. The process blocks for a time that depends on n and on the tick (see "
                "Sleeping)."]

    def shape_program(self, gen, p, prog, focus):
        for _ in range(2 if focus else 1):
            if gen.chance(0.8 if focus else 0.3):
                prog = gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)), f"S{gen.rnd.randint(1, 6)}")
        return prog
