"""Lookahead (see engine/features/lookahead.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.hotlots import held_out
from staminabench.benchmarks.factory_sim.features.kanban import jobs_text
from staminabench.benchmarks.factory_sim.texts import and_list

LIMITS = (1, 2, 3)


class LookaheadDef(FeatureDef):
    NAME = "lookahead"
    TITLE = "Lookahead"
    ADDED = "A queued job whose next operation is at a station with a short queue now comes first in the rule order"
    CROWDS = True  # the rule shows when queues are long

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice(LIMITS), "final": rnd.random() < 0.5}

    def param_changes(self, spec, p, rnd):
        new = rnd.choice([v for v in LIMITS if v != p["limit"]])
        final = ("A job without a next operation is now never clear, instead of always" if p["final"] else
                 "A job without a next operation is now always clear, instead of never")
        return [ParamChange("limit", new, "A queued job is now clear when the queue of the station of its next "
                                          f"operation holds {jobs_text(new)}, instead of {jobs_text(p['limit'])}"),
                ParamChange("final", not p["final"], final)]

    def section(self, spec, p):
        from staminabench.benchmarks.factory_sim.describe import moves_take_time  # describe imports the features
        final = "always" if p["final"] else "never"
        clear = ("The next operation of a job is the first operation that comes after its operation in its route, "
                 "whatever steps come between them. A job whose operation is the last operation of its route has no "
                 "next operation. A queued job is clear when the queue of the station of its next operation holds "
                 f"{jobs_text(p['limit'])}, not counting the job itself when that station is the station of its own "
                 f"queue. A queued job that has no next operation is {final} clear.")
        if spec.has("alternates"):
            clear += (" The station of the next operation is the station that the route gives for it, also when the "
                      "job may move to the alternate of that station later (see Alternates).")
        moments = ["a job that started earlier in the dispatch step has left its queue"]
        if spec.preempts():
            moments.append("a job that was preempted earlier in the step is in the queue of its station")
        when = ("Whether a job is clear is decided each time the rule order is computed, which the dispatch step does "
                "anew in every repetition at a station (see Ticks), with the queues as they are at that moment: "
                f"{and_list(moments)}. Only the jobs in the queue count")
        outside = (["a job that moves to the station and has not entered its queue yet"] if moves_take_time(spec)
                   else []) + (["a job blocked for the station (see Buffers)"] if spec.has("buffers") else [])
        when += f": {and_list(outside, 'and')} {'does' if len(outside) == 1 else 'do'} not count." if outside else "."
        if spec.has("hold") and spec.param("hold", "queued") == "STAY":
            when += " A held job that stays in the queue counts as any other job of the queue (see Hold)."
        return (f"{clear}\n\n{when}\n\nBeing clear changes only the rule order of the queues (see Dispatching rule). It "
                "does not change the priority or the effective priority of a job.")

    def order_rules(self, spec, p):
        text = ("Lookahead changes the rule order (see Lookahead): from the order that the paragraphs above give, the "
                "clear jobs of the queue come first, in that order among themselves, and then the other jobs, in that "
                "order among themselves.")
        others = [word for word, name in (("hot", "hotlots"), ("starving", "starvation")) if spec.has(name)]
        if others:
            text += f" So a clear job comes before every {and_list(others, 'or')} job that is not clear."
        return [text + held_out(spec, "clear or not")]
