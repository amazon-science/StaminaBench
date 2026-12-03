"""Interactivity bonus (see engine/features/interactive.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.decay import ready_block_text

BOUNDS = range(1, 5)
CHILDREN = ("ZERO", "PARENT")


def child_text(child: str) -> str:
    if child == "ZERO":
        return "a bonus of 0"
    return "the bonus of its parent"


class InteractiveDef(FeatureDef):
    NAME = "interactive"
    TITLE = "Interactivity bonus"
    ADDED = ("Every process now has an interactivity bonus, which grows when it blocks, shrinks when its time slice "
             "expires, and raises or lowers its effective priority")

    def sample_params(self, spec, rnd):
        return {"bound": rnd.choice(BOUNDS[:-1]), "child": rnd.choice(CHILDREN)}

    def param_changes(self, spec, p, rnd):
        bound = rnd.choice([v for v in BOUNDS if abs(v - p["bound"]) == 1])
        changes = [ParamChange("bound", bound, f"The interactivity bonus now goes from −{bound} to {bound}, instead "
                                               f"of from −{p['bound']} to {p['bound']}")]
        if spec.has("fork"):
            child = "PARENT" if p["child"] == "ZERO" else "ZERO"
            changes.append(ParamChange("child", child, f"A child process now starts with {child_text(child)}, "
                                                       f"instead of {child_text(p['child'])}"))
        return changes

    def section(self, spec, p):
        k = p["bound"]
        if not spec.has("fork"):
            child = ""
        elif p["child"] == "ZERO":
            child = " A child that an F instruction creates also starts with bonus 0."
        else:
            child = (" A child that an F instruction creates starts with the bonus that its parent, the process "
                     "that created it, has at that moment.")
        unsliced = ("" if spec.sliced() else
                    " Under a policy without time slices, such as the one in force, no process expires, so the bonus "
                    "of a process never shrinks.")
        return (f"Every process has an interactivity bonus, a whole number from −{k} to {k}. A process that a SPAWN "
                f"command creates starts with bonus 0.{child} The bonus changes at two events, at the moment the "
                "simulator writes them:\n\n"
                f"- When a process blocks, that is when the simulator writes `BLOCK` for it, whatever the reason"
                f"{ready_block_text(spec)}, its bonus grows by 1, unless it is {k} already.\n"
                f"- When a process expires, that is when the simulator writes `EXPIRE` for it, its bonus shrinks by "
                f"1, unless it is −{k} already.\n\n"
                "Nothing else changes the bonus: a process keeps it when it wakes, when it is preempted, while it "
                f"runs or waits in the ready queue and in every other state.{unsliced} A process with a positive "
                "bonus has its effective priority raised, and one with a negative bonus has it lowered (see "
                "Processes).")

    def priority_rule(self, spec, p):
        return ("The interactivity bonus b of the process (see Interactivity bonus) raises it by b levels when b is "
                "positive, and lowers it by −b levels when b is negative.")

    def proc_fields(self, spec, p):
        return [f"bonus is the interactivity bonus of the process at the end, from −{p['bound']} to {p['bound']}; a "
                "negative bonus is written with an ASCII minus sign, such as `-1`"]
