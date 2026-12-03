"""Yielding (see engine/features/yielding.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

PLACES = ("HEAD", "TAIL")
WHENS = ("ALWAYS", "OTHERS", "URGENT")


def when_text(when: str) -> str:
    if when == "ALWAYS":
        return "always"
    if when == "OTHERS":
        return "only when the ready queue is not empty"
    return "only when the ready queue holds a process that is at least as urgent as the yielding process"


class YieldDef(FeatureDef):
    NAME = "yielding"
    TITLE = "Yielding"
    ADDED = "Processes can now give up their CPU with the new instruction Y"

    def sample_params(self, spec, rnd):
        return {"place": rnd.choice(PLACES), "when": rnd.choice(WHENS)}

    def param_changes(self, spec, p, rnd):
        place = "TAIL" if p["place"] == "HEAD" else "HEAD"
        out = [ParamChange("place", place, f"A process that yields now enters the ready queue at its {place.lower()} "
                                           f"instead of its {p['place'].lower()}")]
        out += [ParamChange("when", when, f"A Y instruction now yields {when_text(when)}, instead of "
                                          f"{when_text(p['when'])}")
                for when in WHENS if when != p["when"]]
        return out

    def section(self, spec, p):
        if p["when"] == "ALWAYS":
            cond = "A process that takes a Y instruction always yields."
        else:
            cond = (f"A process that takes a Y instruction yields {when_text(p['when'])} at that moment, that is, "
                    "in the completion step after the CPUs before its CPU were handled (see Ticks). The process "
                    "itself is not in the ready queue. When it does not yield, the instruction does nothing, and the "
                    "process goes on with the C instruction after it.")
            if p["when"] == "URGENT":
                cond += " Urgency is that of the effective priority at that moment (see Processes)."
        slice_ = " It starts a new time slice when it is next dispatched." if spec.sliced() else ""
        return (f"{cond}\n\nTo yield, the simulator writes `YIELD <process>`, and the process leaves its CPU and "
                f"enters the ready queue at its {p['place'].lower()}. It can be dispatched again in the dispatch step "
                f"of the same tick, also on another CPU (see Ticks).{slice_}")

    def events(self, spec, p):
        return [Event("YIELD", "process", "The process gave up its CPU.")]

    def instructions(self, spec, p):
        return ["`Y`: yield. The process may give up its CPU without blocking; then it goes on with the C instruction "
                "after it when it is next dispatched (see Yielding)."]

    def ready_entries(self, spec, p):
        return ["when it yields"]

    def head_entries(self, spec, p):
        return ["a process that yields"] if p["place"] == "HEAD" else []

    def shape_program(self, gen, p, prog, focus):
        for _ in range(2 if focus else 1):
            if gen.chance(0.8 if focus else 0.3):
                prog = gen.insert(prog, gen.rnd.choice(gen.c_positions(prog)), "Y")
        return prog
