"""The rule SRPT, shortest remaining processing time, which preempts (see engine/features/srpt.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.wspt import TIES, rule_section, ties_change, urgent_ties_text

MARGINS = (1, 2, 3)


def more_ticks(k: int) -> str:
    return "1 more tick" if k == 1 else f"{k} more ticks"


class SrptDef(FeatureDef):
    NAME = "srpt"
    TITLE = "Shortest remaining processing time"
    RULES = ("SRPT",)
    ADDED = ("A new dispatching rule, `SRPT`, shortest remaining processing time, which preempts, is added and is now "
             "in force")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"margin": rnd.choice(MARGINS), "ties": rnd.choice(TIES)}

    def param_changes(self, spec, p, rnd):
        if spec.rule != "SRPT":
            return []
        margin = rnd.choice([m for m in MARGINS if m != p["margin"]])
        return [ParamChange("margin", margin, f"Under the `SRPT` rule, the first queued job now preempts a job on a "
                                              f"machine only when that job has at least {more_ticks(margin)} left "
                                              f"than it, instead of {more_ticks(p['margin'])}"),
                ties_change("SRPT", p, "equally many ticks left")]

    def section(self, spec, p):
        return rule_section("`SRPT`, shortest remaining processing time,")

    def rule_text(self, spec, p):
        from staminabench.benchmarks.factory_sim.describe import preemption_text, ties_text
        margin = p["margin"]
        than = ("when that job has more ticks left than the first job" if margin == 1 else
                f"when that job has at least {more_ticks(margin)} left than the first job: when its ticks left minus "
                f"those of the first job are {margin} or more")
        return ("The dispatching rule is `SRPT`, shortest remaining processing time. The rule order of a queue puts "
                "first the jobs with the fewest ticks left of their operation (see Routes)."
                + urgent_ties_text(p, "equally many ticks left") + " " + ties_text(spec) + "\n\n"
                "The rule preempts. In the dispatch step, when no job of the queue of a station can start, the first "
                "job of the queue in rule order preempts the job with the most ticks left of its operation on a "
                f"machine of that station, {than} (see Ticks). Among jobs on machines with equally many ticks left, "
                "it preempts the one on the machine that comes last in machine order. The ticks left are those that "
                "the jobs have at that moment, before the run step of the tick. The urgency of a job on a machine "
                "does not count for its preemption: only the ticks left decide which job is preempted and whether it "
                "is. " + preemption_text(spec))

    def rule_summary(self, spec, p, rule):
        return "`SRPT`, shortest remaining processing time"

    def preempts(self, spec):
        return spec.rule == "SRPT"
