"""Statistics (see engine/features/stats.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange

ROUNDINGS = ("FLOOR", "CEIL", "NEAREST")


def rounding_text(rounding: str) -> str:
    if rounding == "FLOOR":
        return "rounded down"
    if rounding == "CEIL":
        return "rounded up"
    return "rounded to the nearest integer, with halves rounded up"


def formula(rounding: str) -> str:
    if rounding == "FLOOR":
        return "⌊x / n⌋"
    if rounding == "CEIL":
        return "⌈x / n⌉"
    return "⌊(2x + n) / (2n)⌋"


class StatsDef(FeatureDef):
    NAME = "stats"
    TITLE = "Statistics"
    ADDED = "The report now gives the response and the turnaround of every process, and their averages"

    def sample_params(self, spec, rnd):
        return {"rounding": rnd.choice(ROUNDINGS)}

    def param_changes(self, spec, p, rnd):
        return [ParamChange("rounding", new, f"The averages of the statistics are now {rounding_text(new)}, instead "
                                             f"of {rounding_text(p['rounding'])}")
                for new in ROUNDINGS if new != p["rounding"]]

    def section(self, spec, p):
        return ("The creation tick of a process is the tick at which it was created. The response of a process is "
                "the tick of its first `DISPATCH` event minus its creation tick; a process that has never been "
                "dispatched has no response. The turnaround of a process is its finish tick minus its creation "
                "tick; a process that has not terminated has no turnaround.\n\n"
                "The average of n values with the total x is "
                f"{formula(p['rounding'])}, that is x / n {rounding_text(p['rounding'])}.")

    def proc_fields(self, spec, p):
        return ["response is the response of the process, or `-` when it has none (see Statistics)",
                "turnaround is the turnaround of the process, or `-` when it has none"]

    def report_lines(self, spec, p):
        return ["`STATS <response> <turnaround>`, where response is the average of the responses of the processes "
                "that have one, and turnaround the average of the turnarounds of the processes that have one (see "
                "Statistics). Each of them is `-` when no process has a value."]
