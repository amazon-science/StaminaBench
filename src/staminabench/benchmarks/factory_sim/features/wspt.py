"""The rule WSPT, weighted shortest processing time (see engine/features/wspt.py), and the texts that the rules WSPT,
LPT and SRPT share."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange

TIES = ("QUEUE", "URGENT")
# Weights by urgency, from the least urgent priority to the most urgent one.
WEIGHTS = (
    (1, 1, 1, 2, 2, 2, 3, 3, 3),
    (1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 1, 2, 2, 3, 3, 4, 4, 5),
    (1, 1, 1, 1, 2, 2, 2, 4, 4),
)


def urgent_ties_text(p, equal: str) -> str:
    """The sentence of a rule on the jobs with `equal`, such as `equally many ticks left`, when the more urgent of
    them come first, else nothing."""
    if p["ties"] != "URGENT":
        return ""
    return f" Among jobs with {equal}, the rule puts the more urgent ones first (see Jobs)."


def ties_change(rule: str, p, equal: str) -> ParamChange:
    if p["ties"] == "QUEUE":
        return ParamChange("ties", "URGENT", f"Under the `{rule}` rule, of two jobs with {equal} the more urgent one "
                                             "now comes first")
    return ParamChange("ties", "QUEUE", f"Under the `{rule}` rule, jobs with {equal} now come by the tie-break of "
                                        "the rules alone, whatever their urgency")


def rule_section(name: str) -> str:
    """The section of a feature that adds one dispatching rule, `name` with its long name."""
    return (f"This section adds the dispatching rule {name} to the rules that the specification can put in force. "
            "While it is in force, the Dispatching rule section gives its rules; while another rule is in force, it "
            "has no effect.")


def weight_table(spec, weights) -> str:
    """The weights of the effective priorities 1 to 9, by urgency: `weights` lists them from the least urgent
    priority to the most urgent one."""
    prios = range(1, 10)
    rank = (lambda k: k) if spec.urgent == "HIGH" else (lambda k: 10 - k)
    return "\n".join([
        "| Effective priority | " + " | ".join(str(k) for k in prios) + " |",
        "|---" * 10 + "|",
        "| Weight | " + " | ".join(str(weights[rank(k) - 1]) for k in prios) + " |",
    ])


class WsptDef(FeatureDef):
    NAME = "wspt"
    TITLE = "Weighted shortest processing time"
    RULES = ("WSPT",)
    ADDED = "A new dispatching rule, `WSPT`, weighted shortest processing time, is added and is now in force"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"weights": rnd.choice(WEIGHTS), "ties": rnd.choice(TIES)}

    def param_changes(self, spec, p, rnd):
        if spec.rule != "WSPT":
            return []
        weights = rnd.choice([w for w in WEIGHTS if w != tuple(p["weights"])])
        return [ParamChange("weights", weights, "Under the `WSPT` rule, the effective priorities now have other "
                                                "weights"),
                ties_change("WSPT", p, "equal ratios")]

    def section(self, spec, p):
        return rule_section("`WSPT`, weighted shortest processing time,")

    def rule_text(self, spec, p):
        from staminabench.benchmarks.factory_sim.describe import ties_text
        return "\n\n".join([
            "The dispatching rule is `WSPT`, weighted shortest processing time. Every job has a weight, which its "
            "effective priority (see Jobs) gives by this table:",
            weight_table(spec, p["weights"]),
            "The ratio of a queued job is its ticks left of its operation (see Routes) divided by its weight. The "
            "rule order of a queue puts first the jobs with the smallest ratio. Ratios are compared exactly, "
            "without division: when a job has a ticks left and the weight v, and another job has b ticks left and "
            "the weight w, the first job has the smaller ratio when a × w < b × v, and the two jobs have equal "
            "ratios when a × w = b × v. For example, a job with 4 ticks left and the weight 2 comes before a job "
            "with 3 ticks left and the weight 1, because 4 × 1 < 3 × 2."
            + urgent_ties_text(p, "equal ratios") + " " + ties_text(spec) + " The rule uses the effective "
            "priorities and the ticks left that the jobs have at the moment it puts the queue in order. The rule "
            "never preempts a job.",
        ])

    def rule_summary(self, spec, p, rule):
        return "`WSPT`, weighted shortest processing time"

    def preempts(self, spec):
        return False
