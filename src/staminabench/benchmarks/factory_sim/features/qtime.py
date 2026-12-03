"""Queue time (see engine/features/qtime.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import ticks_text

MODES = ("SCRAP", "EXPEDITE")
LIMITS = range(5, 11)


def most_urgent(spec) -> int:
    return 9 if spec.urgent == "HIGH" else 1


def has_cleanups(spec) -> bool:
    """Whether the Termination section lists the clean-up of a job that terminates."""
    # not at import time: the registry imports this module
    from staminabench.benchmarks.factory_sim.features import active
    return any(d.termination(spec, p) for d, p in active(spec))


class QtimeDef(FeatureDef):
    NAME = "qtime"
    TITLE = "Queue time"
    ADDED = "A job that waits too long in a queue is now scrapped or rushed"

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice(LIMITS), "mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        limit = rnd.choice([v for v in LIMITS if v != p["limit"] and abs(v - p["limit"]) <= 2])
        if p["mode"] == "SCRAP":
            mode = ParamChange("mode", "EXPEDITE", "A job that is overdue in its queue is now rushed, instead of "
                                                   "scrapped")
        else:
            mode = ParamChange("mode", "SCRAP", "A job that is overdue in its queue is now scrapped, instead of "
                                                "rushed")
        return [mode, ParamChange("limit", limit, f"The queue-time limit is now {ticks_text(limit)} instead of "
                                                  f"{ticks_text(p['limit'])}")]

    def section(self, spec, p):
        limit = p["limit"]
        setup = ", also while its machine is set up for it (see Setups)," if spec.has("setups") else ""
        check = ("The queue age of a queued job at tick t is t − e, where e is the tick of its last `QUEUE` event. At "
                 "the end of the completion step of every tick (see Ticks), the simulator makes the queue-time check. "
                 "It takes the stations in the order of the station letters, and the jobs of the queue of each "
                 f"station one after another, in queue order. Only queued jobs are checked: a job on a machine{setup} "
                 f"and a waiting job are never overdue. A job whose queue age is {limit} or more")
        latest = (f"So a job that enters a queue at tick e and has not started its operation by the dispatch step of "
                  f"tick e + {limit - 1} is overdue at tick e + {limit}, unless it left the queue before.")
        if p["mode"] == "SCRAP":
            paragraphs = [
                check + " is overdue: the simulator writes `QTIME <job> <station>`, with the station of its queue, "
                "then `SCRAPPED <job>`, and the job terminates in the state `SCRAPPED`, so that it leaves its queue. "
                + latest]
            if has_cleanups(spec):
                paragraphs.append(
                    "The clean-up of a scrapped job (see Termination) happens before the check goes on with the next "
                    "job. A job that is no longer in the queue when the check comes to it, or that entered it during "
                    "the check, is not checked.")
            return "\n\n".join(paragraphs)
        return "\n\n".join([
            check + " and that has not been overdue since its last `QUEUE` event is overdue: the simulator writes "
            "`QTIME <job> <station>`, with the station of its queue, and the job is rushed. " + latest,
            "When the check has gone through the queue of a station, the jobs of that queue that became overdue in "
            "it move to the head of the queue, ahead of every other job of the queue, and keep their queue order "
            "among themselves. They do not leave the queue, and no `QUEUE` event is written for them.",
            "A rushed job has the most urgent priority as its effective priority (see Jobs), from its `QTIME` "
            "event until it next leaves a machine, for any reason. So it keeps that priority while it is queued, "
            "also when it leaves its queue and enters another one, and on the machine on which it starts, until it "
            "leaves that machine.",
        ])

    def events(self, spec, p):
        events = [Event("QTIME", "job, station", "The job was overdue in the queue of the station.")]
        if p["mode"] == "SCRAP":
            events.append(Event("SCRAPPED", "job", "The job was scrapped."))
        return events

    def states(self, spec, p):
        return [("SCRAPPED", "it was scrapped")] if p["mode"] == "SCRAP" else []

    def priority_rule(self, spec, p):
        if p["mode"] != "EXPEDITE":
            return None
        return (f"A rushed job (see Queue time) gets the most urgent priority, {most_urgent(spec)}, whatever its "
                "priority after the rules before.")

    def step_notes(self, spec, p):
        after = ", and after the disband check of the gather points" if spec.has("gather") else ""
        return {"COMPLETION": [f"After the last machine{after}, the simulator makes the queue-time check (see Queue "
                               "time)."]}

    def job_fields(self, spec, p):
        return ["overdue is the number of `QTIME` events of the job"]
