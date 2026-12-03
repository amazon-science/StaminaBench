"""The next-queue rules WINQ and NINQ (see engine/features/winq.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.swap import held_stays
from staminabench.benchmarks.factory_sim.texts import and_list

COUNTS = ("QUEUE", "STATION")  # the next queue holds the jobs of the queue, or also those on the machines
RULE_NAMES = {"WINQ": "work in next queue", "NINQ": "number in next queue"}


class WinqDef(FeatureDef):
    NAME = "winq"
    TITLE = "Next queue"
    RULES = ("WINQ", "NINQ")
    ADDED = ("Two new dispatching rules, `WINQ` and `NINQ`, order the queues by the work and the number of the jobs "
             "at the station of the next operation of their jobs, and `WINQ` is now the dispatching rule")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"count": rnd.choice(COUNTS)}

    def param_changes(self, spec, p, rnd):
        if spec.rule not in self.RULES:
            return []
        if p["count"] == "QUEUE":
            return [ParamChange("count", "STATION", "The next queue of a job now also holds the jobs on the machines "
                                                    "of the station of its next operation")]
        return [ParamChange("count", "QUEUE", "The next queue of a job now holds only the jobs in the queue of the "
                                              "station of its next operation, not those on its machines")]

    def section(self, spec, p):
        from staminabench.benchmarks.factory_sim.describe import moves_take_time  # describe imports the features
        machines = p["count"] == "STATION"
        alternate = (" The station of the next operation is the station that the route gives for it, also when the "
                     "job may move to the alternate of that station later (see Alternates)."
                     if spec.has("alternates") else "")
        inspection = (" A job that goes back to an operation after a failed inspection (see Inspection) is at the step "
                      "of that operation again, so that its next operation is the first operation after that step."
                      if spec.has("inspection") else "")
        holds = ("the jobs in the queue of the station of its next operation and the jobs on the machines of that "
                 "station" if machines else "the jobs in the queue of the station of its next operation")
        define = (
            "The next operation of a job is the first operation that comes after its operation in its route, whatever "
            f"steps come between them, in the route that the job has at that moment.{alternate}{inspection} A job "
            "whose operation is the last operation of its route has no next operation. The next queue of a queued "
            f"job that has a next operation holds {holds}, not counting the job itself when that station is the "
            "station of its own queue. The next queue of a job that has no next operation is empty. The number in "
            "next queue of a job is the number of the jobs of its next queue, and its work in next queue is the sum "
            "of their ticks left of their operations (see Routes), 0 when its next queue is empty.")
        moments = ["a job that started earlier in the dispatch step has left its queue"
                   + (" and is on its machine" if machines else "")]
        if spec.preempts():
            moments.append("a job that was preempted earlier in the step is in the queue of its station"
                           + (" and on no machine" if machines else ""))
        when = ("The next queues are computed each time the rule order is computed, which the dispatch step does anew "
                "in every repetition at a station (see Ticks), with the queues" + (", the machines" if machines else "")
                + " and the ticks left as they are at that moment, before the run step of the tick: "
                + and_list(moments) + ".")
        place = "in the queue or on a machine" if machines else "in the queue"
        outside = (["a job that moves to the station and has not entered its queue yet"] if moves_take_time(spec)
                   else []) + (["a job blocked for the station (see Buffers)"] if spec.has("buffers") else [])
        when += f" Only the jobs {place} count"
        when += f": {and_list(outside, 'and')} {'does' if len(outside) == 1 else 'do'} not count." if outside else "."
        if held_stays(spec):
            when += " A held job that stays in the queue counts as any other job of the queue (see Hold)."
        if machines:
            stops = [text for text, on in (("set up for it (see Setups)", spec.has("setups")),
                                           ("down (see Breakdowns)", spec.has("breakdowns")),
                                           ("in a break (see Shifts)", spec.has("shifts")),
                                           ("warming up (see Warmup)", spec.has("warmup"))) if on]
            also = f", also while the machine is {and_list(stops, 'or')}" if stops else ""
            when += (f" A job is on a machine from its `START` event until it leaves the machine{also}, and it counts "
                     "with its ticks left of that moment.")
            if spec.has("buffers"):
                when += " A blocked job is on no machine, also when it holds a machine (see Buffers)."
        example = ("For example, a job with the route `A2,W3,B4,C1` in the queue of station A has its next operation "
                   "at station B. When the queue of station B holds two jobs, with 3 ticks and 1 tick left, "
                   + ("and no job is on a machine of station B, " if machines else "")
                   + "the job has the number 2 and the work 4 in next queue. In the queue of station C, the same job "
                   "has no next operation, so that its number and its work in next queue are 0.")
        return "\n\n".join([
            "The dispatching rules `WINQ`, work in next queue, and `NINQ`, number in next queue, order the queue of a "
            "station by the next queues of its jobs (see Dispatching rule). While another rule is in force, this "
            "section has no effect.", define, when, example])

    def rule_summary(self, spec, p, rule):
        return f"`{rule}`, {RULE_NAMES[rule]}"

    def rule_text(self, spec, p):
        from staminabench.benchmarks.factory_sim.describe import ties_text  # describe imports the features
        least = "the least work in next queue" if spec.rule == "WINQ" else "the smallest number in next queue"
        return (f"The dispatching rule is `{spec.rule}`, {RULE_NAMES[spec.rule]}. The rule order of a queue puts "
                f"first the jobs with {least} (see Next queue). {ties_text(spec)} The rule never preempts a job.")

    def preempts(self, spec):
        return False
