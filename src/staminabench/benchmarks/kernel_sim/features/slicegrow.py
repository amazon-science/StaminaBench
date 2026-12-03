"""Growing time slices (see engine/features/slicegrow.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.decay import lengthen, ready_block_text

MAXES = (2, 4, 8)
BLOCKS = ("RESET", "HALVE")


def block_text(block: str) -> str:
    if block == "RESET":
        return "goes back to 1"
    return "is halved: it becomes ⌊f / 2⌋, where f is its factor before, but at least 1"


def sources_text(spec, features) -> str:
    """The sections that give the length of the time slice before a feature, the Scheduling policy section and those
    of `features` that are on, with their verb."""
    from staminabench.benchmarks.kernel_sim.describe import and_list
    titles = {"slices": "Time slices by priority", "slicegrow": "Growing time slices"}
    sections = ["the Scheduling policy section"] + [titles[name] for name in features if spec.has(name)]
    return and_list(sections) + (" give" if len(sections) > 1 else " gives")


def doubling_text(most: int) -> str:
    steps = {2: "1 becomes 2, and 2 stays 2", 4: "1 becomes 2, 2 becomes 4, and 4 stays 4",
             8: "1 becomes 2, 2 becomes 4, 4 becomes 8, and 8 stays 8"}
    return steps[most]


class SlicegrowDef(FeatureDef):
    NAME = "slicegrow"
    TITLE = "Growing time slices"
    ADDED = "A process whose time slice expires now gets a longer time slice, until it blocks"

    def sample_params(self, spec, rnd):
        return {"max": rnd.choice(MAXES[:2]), "block": rnd.choice(BLOCKS)}

    def param_changes(self, spec, p, rnd):
        most = rnd.choice([v for v in MAXES if v in (2 * p["max"], p["max"] // 2)])
        block = "HALVE" if p["block"] == "RESET" else "RESET"
        return [ParamChange("max", most, f"The slice factor of a process now grows up to {most}, instead of "
                                         f"{p['max']}"),
                ParamChange("block", block, f"When a process blocks, its slice factor now "
                                            f"{block_text(block).split(':')[0]}, instead of "
                                            f"{'being halved' if block == 'RESET' else 'going back to 1'}")]

    def section(self, spec, p):
        by_priority = (", and L is the length that Time slices by priority computes from that slice, as for every "
                       "other policy" if spec.has("slices") else ", and L is that slice")
        mlfq = (" Under the policy `MLFQ`, the time slice that the Scheduling policy section gives for the process is "
                f"the slice of the level that the process has at the moment of the check{by_priority}; at an expiry, "
                "the process both moves down a level and doubles its factor."
                if spec.has("mlfq") else "")
        return (f"Every process has a slice factor, which is 1 when the process is created. When a process expires, "
                f"that is when the simulator writes `EXPIRE` for it, its factor doubles, up to at most {p['max']}: "
                f"{doubling_text(p['max'])}. When a process blocks, that is when the simulator writes `BLOCK` for it, "
                f"whatever the reason{ready_block_text(spec)}, its factor {block_text(p['block'])}. Nothing else "
                "changes the factor: a process keeps it when it is preempted, when it wakes, while it waits in the "
                "ready queue and in every other state.\n\n"
                "Whenever the completion step checks whether a process has run a whole time slice, the length of its "
                "time slice is f × L, where f is the factor of the process at that moment and L is the length that "
                f"{sources_text(spec, ('slices',))} for the process. A process has run a whole time slice when "
                "the number of ticks that it has run in its time slice is at least f × L, and this takes the place "
                "of the rule with L alone. A process that expires has been checked with the factor it had before "
                f"the expiry doubles it.{mlfq}\n\n"
                "These rules apply to every scheduling policy with time slices. A policy without time slices is not "
                "affected.")

    def shape_program(self, gen, p, prog, focus):
        """In focus, one C instruction gets longer, so that a process expires several times in a row."""
        return lengthen(gen, prog, 6, 14) if focus and gen.chance(0.8) else prog
