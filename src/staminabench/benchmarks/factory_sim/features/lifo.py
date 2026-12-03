"""The rule LIFO, last in, first out (see engine/features/lifo.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.swap import held_stays
from staminabench.benchmarks.factory_sim.features.wspt import rule_section
from staminabench.benchmarks.factory_sim.texts import and_list

BYS = ("EVENT", "TICK")  # the later of two entries comes first, or the entries of one tick rank equal


def head_entries(spec) -> bool:
    """Whether a job can enter a queue at its head (see describe.queues)."""
    from staminabench.benchmarks.factory_sim.features import active  # the registry imports this module
    return (spec.preempts() and spec.preempted_to == "HEAD") or any(d.head_entries(spec, p) for d, p in active(spec))


class LifoDef(FeatureDef):
    NAME = "lifo"
    TITLE = "Last in, first out"
    RULES = ("LIFO",)
    ADDED = "A new dispatching rule, `LIFO`, last in, first out, is added and is now in force"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"by": rnd.choice(BYS)}

    def param_changes(self, spec, p, rnd):
        if spec.rule != "LIFO":
            return []
        if p["by"] == "EVENT":
            return [ParamChange("by", "TICK", "Under the `LIFO` rule, jobs that entered their queue at the same tick "
                                              "now rank equal, instead of the later entry coming first")]
        return [ParamChange("by", "EVENT", "Under the `LIFO` rule, of two jobs that entered their queue at the same "
                                           "tick, the later entry now comes first, instead of the two ranking equal")]

    def section(self, spec, p):
        return rule_section("`LIFO`, last in, first out,")

    def rule_text(self, spec, p):
        from staminabench.benchmarks.factory_sim.describe import ties_text  # describe imports the features
        entry = ("The entry of a job in a queue is its last `QUEUE` event, the event with which it entered the queue "
                 "that holds it.")
        if p["by"] == "EVENT":
            order = ("The rule order of a queue puts first the job that entered the queue last: the jobs come in the "
                     "reverse order of their entries in the output, so that of two jobs of the queue, the one whose "
                     "entry comes later in the output comes first, also when the two entries have the same tick. No "
                     "two jobs of a queue rank equal.")
            reads = "The rule reads only the entries, not the queue order."
            head = ("ranks by its entry as any other job: it comes first only when no other job of the queue entered "
                    "it later")
            kept = "its entry, and so its place in the rule order"
        else:
            order = ("The rule order of a queue puts first the jobs that entered the queue at the latest tick: of two "
                     "jobs of the queue, the one whose entry has the larger tick comes first, and two jobs whose "
                     "entries have the same tick rank equal. " + ties_text(spec))
            reads = "Apart from that tie-break, the rule reads only the entries, not the queue order."
            head = "ranks by the tick of its entry as any other job"
            kept = "its entry"
        if head_entries(spec):
            reads += f" So a job that entered the queue at its head (see Queues) {head}."
        moves = [text for text, on in (
            ("a queued job that an EXPEDITE command moves to the head of its queue (see Expedite)",
             spec.has("expedite") and spec.param("expedite", "head")),
            ("an overdue job that the queue-time check moves to the head of its queue (see Queue time)",
             spec.has("qtime") and spec.param("qtime", "mode") == "EXPEDITE"),
            ("the two jobs of a SWAP command that succeeds (see Swap)", spec.has("swap"))) if on]
        keeps = ""
        if moves:
            keeps = (f" A job that changes its place in its queue without a `QUEUE` event keeps {kept}: "
                     f"{and_list(moves)}.")
        if held_stays(spec):
            keeps += " A held job that stays in its queue (see Hold) keeps its entry."
        return " ".join([
            "The dispatching rule is `LIFO`, last in, first out.", entry, order, reads + keeps,
            "A job that leaves its queue and enters a queue again, for any reason, has a new entry. The rule never "
            "preempts a job.",
        ])

    def rule_summary(self, spec, p, rule):
        return "`LIFO`, last in, first out"

    def preempts(self, spec):
        return False
