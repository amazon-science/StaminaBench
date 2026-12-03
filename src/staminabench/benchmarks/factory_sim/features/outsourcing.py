"""Outsourcing (see engine/features/outsourcing.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import ticks_text

PICKS = ("ARRIVING", "LEAST")
LIMITS = (2, 3)  # with buffers, a queue of 4 jobs at a station that a job moves to is too rare to test
EXTRAS = (1, 2, 3)


def hot_station(spec) -> str:
    """The station whose queue the routes in focus fill: the one whose alternate, if any, and itself have the largest
    buffers, and then the one with the fewest machines. A job that the alternates send away fills the queue of the
    alternate, which must then be as long."""
    letters = spec.station_names()
    caps = dict(zip(letters, spec.param("buffers", "caps") if spec.has("buffers") else [0] * len(letters)))
    alt = dict(zip(letters, spec.param("alternates", "alt") if spec.has("alternates") else letters))
    machines = dict(zip(letters, spec.stations))
    return max(letters, key=lambda s: (caps[alt[s]], caps[s], -machines[s]))


def crowd_route(gen, route, hot: str):
    """`route` with most operations at station `hot`, often several in a row, so that the queue of `hot` grows: a job
    that moves to the station of the operation it started last skips the buffer check."""
    shaped = []
    for token in route:
        if gen.is_operation(token) and gen.chance(0.8):
            token = hot + token[1:]
        shaped.append(token)
        if gen.is_operation(token) and token[0] == hot and gen.chance(0.5):
            shaped.append(gen.operation(hot))
    return shaped


def pick_text(pick: str) -> str:
    if pick == "ARRIVING":
        return "the job that moves to it"
    return "the least urgent of the jobs of its queue and the job that moves to it"


class OutsourcingDef(FeatureDef):
    NAME = "outsourcing"
    TITLE = "Outsourcing"
    ADDED = ("A station whose queue is long now outsources operations: a job then takes its operation off-site "
             "instead of waiting in the queue")
    CROWDS = True  # a queue must hold the limit, and with alternates the queue of the alternate too

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice((2, 2, 3)), "extra": rnd.choice(EXTRAS), "pick": rnd.choice(PICKS)}

    def param_changes(self, spec, p, rnd):
        new = "LEAST" if p["pick"] == "ARRIVING" else "ARRIVING"
        limit = rnd.choice([v for v in LIMITS if v != p["limit"]])
        extra = rnd.choice([v for v in EXTRAS if v != p["extra"]])
        return [
            ParamChange("pick", new, f"An overloaded station now outsources {pick_text(new)}, instead of "
                                     f"{pick_text(p['pick'])}"),
            ParamChange("limit", limit, f"A station is now overloaded when its queue holds at least {limit} jobs, "
                                        f"instead of {p['limit']}"),
            ParamChange("extra", extra, f"An outsourced operation now takes {ticks_text(extra)} more than its ticks "
                                        f"left, instead of {ticks_text(p['extra'])}"),
        ]

    def section(self, spec, p):
        from staminabench.benchmarks.factory_sim.describe import moves_take_time  # describe imports the features
        limit, extra = p["limit"], p["extra"]
        moment = (" When the move takes time (see Routes), the station is checked when the wait for the move ends, "
                  "right after the `WAKE` event of the job, and not when the job begins to move. So a job that is "
                  "outsourced when it arrives has waited for its move to the station first."
                  if moves_take_time(spec) else "")
        unchecked = ""
        if spec.has("buffers"):
            unchecked += (" A job that moves is checked only after it passed the check of the buffer of the station "
                          "(see Buffers): a job that is blocked for the station is not checked then, but only once it "
                          "is unblocked, when it is about to enter the queue.")
        if spec.has("hold"):
            unchecked += (" A held job that moves (see Hold) is not checked: it enters the state `HELD` instead of the "
                          "queue, and no job is outsourced. When it is freed later, it enters the queue as a freed "
                          "job, not as a job that moves, so that it is not checked then either.")
            if p["pick"] == "LEAST" and spec.param("hold", "queued") == "STAY":
                unchecked += (" A held job in the queue is one of the jobs of the queue for the choice of the job "
                              "that is outsourced: to be outsourced is not to start an operation. When it is "
                              "outsourced, it leaves the queue and waits off-site as any other job, and when its wait "
                              "ends while it is still held, it enters the state `HELD` (see Hold).")
        if p["pick"] == "ARRIVING":
            who = ("the job that moves is outsourced instead of entering the queue (see below), and the jobs of the "
                   "queue stay in it.")
        else:
            who = ("the least urgent job among the jobs of the queue and the job that moves is outsourced (see below), "
                   "by their effective priorities at that moment (see Jobs). Among equally urgent jobs, the one that "
                   "comes last in this list is outsourced: the jobs of the queue in queue order, and then the job "
                   "that moves. When the outsourced job is the job that moves, it is outsourced instead of entering "
                   "the queue. Otherwise the outsourced job leaves the queue and is outsourced first, with its "
                   "`OUTSOURCE` and `WAIT` events, and then the job that moves enters the queue, with its `QUEUE` "
                   "event.")
        parts = [
            f"A station is overloaded when its queue holds at least {limit} jobs. Whenever a job that moves to the "
            f"station of an operation is about to enter the queue of that station, the station is checked first, "
            f"with the jobs that its queue holds at that moment.{moment} When the station is overloaded, {who}"
            f"{unchecked}",
        ]
        left = "n is its ticks left of the operation"
        unless_held = ", unless it is held (see Hold)" if spec.has("hold") else ""
        if p["pick"] == "LEAST" and spec.preempts() and spec.resume:
            left += (", which for a job of the queue that was preempted can be fewer than the ticks of the operation "
                     "(see Dispatching rule)")
        parts.append(
            "An outsourced job takes its operation off-site: the simulator writes `OUTSOURCE <job> <station>`, and the "
            f"job waits: the simulator writes `WAIT <job> OUTSOURCED`. Its wait ends at tick t + n + {extra}, where t "
            f"is the tick of the step in which it was outsourced and {left}. While it waits off-site, the job has "
            "taken the step of that operation, and the next step of its route is the step after it. When its wait "
            "ends, its operation ends, without a `FINISH` event, and the job wakes and goes on with its route after "
            "that operation (see Jobs). "
            "When that operation is the last step of its route, the job finishes its route at once, in the step in "
            f"which its wait ends{unless_held}: the simulator writes `DONE` right after its `WAKE` event, and the job "
            "enters the state `DONE`. No machine processes an outsourced operation, so it adds nothing to the work "
            "time of the job or to the busy time and the starts of a machine, and the job is in no queue while it "
            "waits off-site."
            + (" An outsourced operation needs no setup and does not change the family of any machine (see Setups)."
               if spec.has("setups") else "")
            + (" A job that is cancelled while it waits off-site terminates without its operation ending (see "
               "Cancelling)." if spec.has("cancel") else ""))
        if moves_take_time(spec) or spec.has("buffers"):
            rules = "see Routes and Buffers" if moves_take_time(spec) and spec.has("buffers") else (
                "see Routes" if moves_take_time(spec) else "see Buffers")
            parts.append(f"For the moves of a job ({rules}), an outsourced operation counts as an operation that the "
                         "job started at its station: after it, the station of that operation is the station of the "
                         "operation that the job started last, also when that operation is the first one of its "
                         "route.")
        others = ("Only a job that moves to the station of an operation can make a station outsource a job. A job "
                  "that enters a queue in any other way enters it whatever the length of the queue, and no job is "
                  "outsourced then.")
        if spec.preempts():
            others += " So a preempted job always enters the queue of its station again."
        parts.append(others)
        return "\n\n".join(parts)

    def finish_exceptions(self, spec, p):
        return ["a job whose last operation is outsourced (see Outsourcing)"]

    def events(self, spec, p):
        return [Event("OUTSOURCE", "job, station", "The operation of the job at the station was outsourced.")]

    def wait_reasons(self, spec, p):
        return [("OUTSOURCED", "an outsourced operation (see Outsourcing)")]

    def queue_exits(self, spec, p):
        return ["when it is outsourced (see Outsourcing)"] if p["pick"] == "LEAST" else []

    def job_fields(self, spec, p):
        return ["outsourced is the number of `OUTSOURCE` events of the job"]

    def shape_route(self, gen, p, route, focus):
        """In focus, most operations go to one station, often several in a row, so that its queue grows past the
        limit: a job that moves to the station of the operation it started last skips the buffer check."""
        if not focus:
            return route
        return crowd_route(gen, route, hot_station(gen.spec))
