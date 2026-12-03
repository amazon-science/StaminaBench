"""Pinning (see engine/features/pinning.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.reserve import not_idle_conditions
from staminabench.benchmarks.factory_sim.texts import and_list

MISSING = ("ANY", "TOP")
MODES = ("ONLY", "PREFER")
NUMBERS = (1, 2, 3)

MISSING_SUMMARIES = {
    "ANY": "At a station without a machine of its pin number, a pinned job now can start on every machine of the "
           "station, instead of only on the one with the highest number",
    "TOP": "At a station without a machine of its pin number, a pinned job now can start only on the machine of the "
           "station with the highest number, instead of on every machine",
}
MODE_SUMMARIES = {
    "ONLY": "A pinned job now can start only on its pin machine, instead of also on another machine of its station "
            "while its pin machine does not count as idle",
    "PREFER": "A pinned job now can also start on another machine of its station while its pin machine does not "
              "count as idle, instead of only on its pin machine",
}


def waits_for_last(spec) -> bool:
    return spec.has("lastmachine") and spec.param("lastmachine", "wait")


def idle_text(spec) -> str:
    """When a machine counts as idle in the dispatch step, with the rules of the features in force."""
    conditions = [text for _, text in not_idle_conditions(spec)] + [text for text, on in (
        ("its station is paused (see Pause)", spec.has("pause")),
        ("its station has reached its quota (see Start quotas)", spec.has("quota"))) if on]
    if not conditions:
        return "A machine counts as idle at a moment of the dispatch step when it holds no job."
    return ("A machine counts as idle at a moment of the dispatch step when it holds no job and no rule keeps it from "
            f"counting as idle then (see Ticks): it does not count as idle when {and_list(conditions, 'or')}.")


class PinningDef(FeatureDef):
    NAME = "pinning"
    TITLE = "Pinning"
    ADDED = "An operation can now be pinned to the machine of one number of its station, with the new step U"
    RESTRICTS_MACHINES = True

    def sample_params(self, spec, rnd):
        return {"missing": rnd.choice(MISSING), "mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        missing = "TOP" if p["missing"] == "ANY" else "ANY"
        mode = "PREFER" if p["mode"] == "ONLY" else "ONLY"
        return [ParamChange("missing", missing, MISSING_SUMMARIES[missing]),
                ParamChange("mode", mode, MODE_SUMMARIES[mode])]

    def section(self, spec, p):
        return "\n\n".join([self.pins_text(spec, p), self.restriction_text(spec, p), self.others_text(spec)]
                           + self.route_texts(spec))

    def pins_text(self, spec, p) -> str:
        if p["missing"] == "ANY":
            missing = ("the operation has no pin machine there, and the pin does not restrict the job at that "
                       "station")
        else:
            missing = ("the pin machine of the operation there is the last machine of the station, the one with "
                       "the highest number")
        alternate = (", also when that station is an alternate (see Alternates)" if spec.has("alternates") else "")
        return ("An operation is pinned to number k when the step right before it in the route of the job is `U<k>` "
                "(see Routes); every other operation is not pinned. The pin machine of a pinned operation is the "
                "machine whose name is the letter of the station of the operation followed by k, where the station "
                "of the operation is the station whose queue holds the job, the station that the job moved to for "
                f"the operation{alternate}. At a station that has fewer than k machines, so that it has no machine of "
                f"number k, {missing}. A job is pinned while it is in a queue or on a machine for a pinned operation; "
                "the pin holds for every start of that operation and for no other operation of the job.")

    def restriction_text(self, spec, p) -> str:
        if p["mode"] == "ONLY":
            rule = ("In the dispatch step, a job whose operation has a pin machine can start it only on its pin "
                    "machine: while that machine does not count as idle, or a rule of another section keeps the "
                    "job from starting on it, the job stays in the queue, also when other machines of the station "
                    "are idle, and jobs after it in rule order can start before it (see Ticks).")
            if spec.preempts():
                rule += (" This holds also when the job preempts: such a job can preempt only the job on its pin "
                         "machine (see Dispatching rule).")
        else:
            rule = ("In the dispatch step, a job whose operation has a pin machine can start it on its pin machine, "
                    "and on another machine of its station only while its pin machine does not count as idle. So "
                    "while its pin machine counts as idle, the job can start only on it, also when a rule of "
                    "another section keeps it from starting there; while its pin machine holds a job or does not "
                    "count as idle for another reason, the job can start on every machine of the station that the "
                    "other rules allow.")
            if spec.preempts():
                rule += (" This holds also when the job preempts (see Dispatching rule): while its pin machine "
                         "counts as idle, such a job preempts no job, and otherwise it can preempt a job on any "
                         "machine of its station that the other rules allow.")
        return rule + " " + idle_text(spec) + " A pin never makes a job leave a machine."

    def others_text(self, spec) -> str:
        parts = ["A pin holds together with every rule of another section that keeps a job from starting on some "
                 "machines: a pinned job can start only on a machine that all of these rules allow."]
        wins = []
        if spec.has("reserve") and spec.param("reserve", "kept") == "LAST":
            parts.append("So a job that is not urgent cannot start on its pin machine while that machine is kept for "
                         "urgent jobs (see Reserve).")
        elif spec.has("reserve"):
            wins.append("A job whose pin machine is the machine kept for urgent jobs at its station (see Reserve) is "
                        "not restricted by its pin at a moment when it is not urgent: by the rules of Reserve, it can "
                        "then start on the other machines of the station and never on the kept one. When it is "
                        "urgent, its pin restricts it as usual.")
        if spec.has("eligibility"):
            wins.append("A job whose RELEASE command has the key `only` (see Eligibility) is never restricted by a "
                        "pin: for such a job, the restriction of Eligibility holds instead, also for a pinned "
                        "operation.")
        if waits_for_last(spec):
            wins.append("A job that has a last machine at the station of its operation (see Last machine) is not "
                        "restricted by a pin there: for such a job, the rule of Last machine holds instead, so that it "
                        "can start only on its last machine, also for a pinned operation.")
        if wins:
            parts.append("Some rules of other sections win over a pin instead, as follows.")
        return " ".join(parts + wins)

    def route_texts(self, spec) -> list:
        texts = []
        again = []
        if spec.has("inspection"):
            again.append("A job that goes back to an operation after a failed inspection (see Inspection) takes that "
                         "operation again, so that it is pinned again when the step right before it is `U<k>`, "
                         "although it does not take that U step again and the simulator writes no `PIN` for it.")
        if spec.has("defects"):
            again.append("A job that repeats a defective operation (see Defects) is still in the queue or on a "
                         "machine for that operation, so that the pin holds for the repeated operation too.")
        if again:
            texts.append(" ".join(again))
        if spec.has("reroute"):
            reroute = ("A REROUTE command (see Rerouting) keeps every step of the route before the next operation of "
                       "the job. So when the new route replaces the next operation and the step right before that "
                       "operation is `U<k>`, that step stays, right before the first operation of the new route, "
                       "which is then pinned to number k.")
            if spec.param("reroute", "mode") == "AFTER":
                reroute += (" When the new route replaces only the steps after the operation of a job on a machine, "
                            "a step `U<k>` right after that operation is one of them, so that the first operation of "
                            "the new route is not pinned.")
            texts.append(reroute)
        if spec.has("replace") and spec.param("replace", "route") != "WHOLE":
            texts.append("The route of a replacement begins with the next operation of the job, without the step "
                         "right before it (see Replacement), so that the first operation of a replacement is not "
                         "pinned.")
        return texts

    def steps(self, spec, p):
        return ["`U<k>`: the operation right after this step is pinned to the machine of number k of its station "
                "(see Pinning). The simulator writes `PIN <job> <k>`, and the job goes on with its route at once."]

    def workload_notes(self, spec, p):
        return ["In the step `U<k>`, k is a machine number, 1, 2 or 3, which the factory need not have at every "
                "station (see Pinning)."]

    def events(self, spec, p):
        return [Event("PIN", "job, number", "The job took a U step with the number.")]

    def order_rules(self, spec, p):
        """The sentence that eligibility, or else lastmachine when its jobs wait, writes when it is on."""
        if not spec.preempts() or spec.has("eligibility") or waits_for_last(spec):
            return []
        return ["A queued job can preempt only a job on a machine that it can start on (see Pinning): the rules of "
                "preemption leave the jobs on the other machines of the station out. When the first job of the "
                "queue in rule order can start on none of the machines of its station that hold a job, no job is "
                "preempted there, also when another job of the queue could preempt one."]

    def step_notes(self, spec, p):
        return {"DISPATCH": ["A pin can keep a job from starting on an idle machine (see Pinning)."]}

    def report_lines(self, spec, p):
        return ["A line per machine, in machine order: `PINS <machine> <starts>`, where starts is the number of "
                "`START` events on the machine of jobs whose operation is pinned, whether or not the pin restricts "
                "the job."]

    def shape_route(self, gen, p, route, focus):
        """U steps before some operations; in focus, more of them, and their operations mostly at stations with
        several machines, where a pin matters."""
        multi = [s for s, n in zip(gen.spec.station_names(), gen.spec.stations) if n >= 2]
        for _ in range(2 if focus else 1):
            if not gen.chance(0.85 if focus else 0.4):
                continue
            i = gen.rnd.choice(gen.gaps(route))
            route = gen.insert(route, i, f"U{gen.rnd.choice(NUMBERS)}")
            if focus and multi and gen.chance(0.7):
                route[i + 2] = gen.rnd.choice(multi) + route[i + 2][1:]
        return route
