"""Maximum flow time (see engine/features/maxflow.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange

MODES = ("NOW", "AFTER")
POINTS = ("START", "COMPLETION")  # the jobs expire before the completion step, or right after it
LIMITS = range(25, 46)


def point_text(point: str) -> str:
    return {"START": "at the start of the tick, before the completion step",
            "COMPLETION": "right after the completion step"}[point]


class MaxflowDef(FeatureDef):
    NAME = "maxflow"
    TITLE = "Maximum flow time"
    ADDED = "A job can now exist only for a limited time after it is created, after which it is cancelled"

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice(LIMITS), "mode": rnd.choice(MODES), "point": rnd.choice(POINTS)}

    def param_changes(self, spec, p, rnd):
        limit = rnd.choice([v for v in LIMITS if v != p["limit"] and abs(v - p["limit"]) <= 5])
        mode = (ParamChange("mode", "AFTER", "An expired job on a machine is now cancelled only when it leaves the "
                                             "machine, instead of at once") if p["mode"] == "NOW" else
                ParamChange("mode", "NOW", "An expired job on a machine is now cancelled at once, instead of when it "
                                           "leaves the machine"))
        point = "COMPLETION" if p["point"] == "START" else "START"
        return [ParamChange("limit", limit, f"A job can now exist for at most {limit} ticks after it is created instead "
                                            f"of {p['limit']}"), mode,
                ParamChange("point", point, f"Jobs now expire {point_text(point)}, instead of "
                                            f"{point_text(p['point'])}")]

    def section(self, spec, p):
        limit = p["limit"]
        at_once = "the simulator writes `CANCELLED <job>`, and the job terminates in the state `CANCELLED`"
        unfinished = (", even when it has no ticks left of its operation: it does not end the operation and the "
                      "simulator writes no `FINISH`" if p["point"] == "START" else "")
        events = "`FINISH` or `PREEMPT`" if spec.preempts() else "`FINISH`"
        if p["mode"] == "NOW":
            cancel = (f"Then it is cancelled at once: {at_once}. A queued job leaves its queue, a job on a machine "
                      f"leaves the machine{unfinished}, and the wait of a waiting job ends without a wakeup.")
        else:
            cancel = (f"Then a job that is not on a machine is cancelled at once: {at_once}. A queued job leaves its "
                      "queue, and the wait of a waiting job ends without a wakeup. A job on a machine is not cancelled "
                      "at once: it stays on the machine and is processed as usual until it leaves the machine, for "
                      f"any reason. Right after the event with which it leaves the machine, such as {events}, the "
                      "simulator writes `CANCELLED <job>`, and the job terminates in the state "
                      "`CANCELLED`, instead of going on with its route, finishing its route or entering a queue.")
        when = ("At the start of every tick t, before step 1 (see Ticks)" if p["point"] == "START" else
                "In every tick t, right after the completion step and before the end check (see Ticks)")
        created = ((["a child of an S step (see Splitting)"] if spec.has("split") else [])
                   + (["a replacement (see Replacement)"] if spec.has("replace") else []))
        who = f"Every job, also {' or '.join(created)}," if created else "A job"
        factory = (", whether or not it is in the factory in the sense of the WIP limit (see WIP limit)"
                   if spec.has("conwip") else "")
        text = (f"{who} may exist for at most {limit} ticks after it is created{factory}: a job created at tick c "
                f"expires in tick c + {limit}, {point_text(p['point'])}, unless it has terminated before. A job "
                "expires only once.\n\n"
                f"{when}, every job that was created at tick t − {limit} and has not terminated expires. The jobs "
                "expire one after another, in the order in which they were created. For each one, the simulator "
                f"writes `EXPIRED <job>`. {cancel} The clean-up of a termination follows at once (see Termination), "
                "before the next job expires, and a job that has terminated when its turn comes is skipped.")
        cancel_def = spec.params("cancel")
        if cancel_def:
            text += ("\n\nAn expiry is not a CANCEL command (see Cancelling): a CANCEL command for an expired job acts "
                     "as for any other job.")
            if cancel_def["mode"] == "AFTER":
                text += (" A job on a machine whose cancel is pending expires as any other job"
                         + (". It is cancelled at once, and the simulator writes one `CANCELLED <job>`, with its "
                            "expiry." if p["mode"] == "NOW" else
                            ". When the job has expired and its cancel is pending when it leaves the machine, it is "
                            "cancelled only once: the simulator writes one `CANCELLED <job>`, right after the event "
                            "with which it leaves the machine."))
        return text

    def finish_exceptions(self, spec, p):
        return ["a job that expires while it is on a machine (see Maximum flow time)"] if p["mode"] == "AFTER" else []

    def events(self, spec, p):
        return [Event("EXPIRED", "job", "The job reached the maximum flow time."),
                Event("CANCELLED", "job", "The job was cancelled.")]

    def states(self, spec, p):
        return [("CANCELLED", "it was cancelled")]

    def step_notes(self, spec, p):
        note = "the jobs that reach the maximum flow time at tick t expire (see Maximum flow time)."
        if p["point"] == "START":
            return {"START": ["Before step 1, " + note]}
        before = ((["the disband check of the gather points"] if spec.has("gather") else [])
                  + (["the queue-time check"] if spec.has("qtime") else []))
        after = f", and after {' and '.join(before)}" if before else ""
        return {"COMPLETION": [f"After the last machine{after}, " + note]}

    def shape_route(self, gen, p, route, focus):
        """In focus, a long cure or a long operation that keeps some jobs in the factory close to the limit, the
        latter so that some of them expire on a machine."""
        if focus and gen.chance(0.4):
            ticks = max(1, p["limit"] + gen.rnd.randint(-25, -5))
            route = gen.insert(route, gen.rnd.choice(gen.gaps(route)), f"W{ticks}")
        if focus and gen.chance(0.3):
            i = gen.rnd.choice(gen.op_positions(route))
            route = route[:i] + [f"{route[i][0]}{gen.rnd.randint(8, 18)}"] + route[i + 1:]
        return route
