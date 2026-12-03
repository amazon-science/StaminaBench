"""Buffers (see engine/features/buffers.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list

CAPACITIES = (1, 2, 2, 3, 3)
MIN_CAP, MAX_CAP = 1, 3
ORDERS = ("FIFO", "PRIORITY")


def moves_take_time(spec) -> bool:
    """Whether a move to another station can be a wait for a move."""
    # describe imports this module
    from staminabench.benchmarks.factory_sim.describe import moves_take_time as core_moves_take_time
    return core_moves_take_time(spec)


def pick_text(p) -> str:
    if p["order"] == "FIFO":
        return "the job at the head of its blocked list, the one that was blocked first"
    return ("the most urgent job of its blocked list, by its effective priority at that moment (see Jobs), and among "
            "equally urgent ones the one that was blocked first")


def order_summary(order: str) -> str:
    return {"FIFO": "the job that was blocked first", "PRIORITY": "the most urgent blocked job"}[order]


def held_text(spec) -> str:
    """What the rules of the other features in force that ask whether a machine holds a job make of a machine that
    a blocked job holds, or ''."""
    energy = spec.params("energy")
    sentences = [text for text, on in (
        ("It draws no power (see Energy).", energy and energy["release"] == "NOW"),
        ("It draws power only until the end of the tick of the `FINISH` event with which the blocked job left it, "
         "and the end of the hold is not a job leaving it (see Energy).", energy and energy["release"] == "TICK"),
        ("It counts as a machine that holds no job for the kanban limit (see Kanban).", spec.has("kanban")),
        ("A RECALL command that names it fails (see Recall).", spec.has("recall")),
        ("It begins a maintenance when it is due (see Maintenance).", spec.has("maintenance")),
        ("A DOWN command that breaks it down finds no job on it, and the blocked job keeps holding it (see "
         "Breakdowns).", spec.has("breakdowns"))) if on]
    if not sentences:
        return ""
    return " ".join([" Every other rule that asks whether a machine holds a job takes it as a machine that holds no "
                     "job."] + sentences)


def terminated_text(spec) -> str:
    """The sentence on a terminated job that is still in a blocked list, when a clean-up of another feature comes
    before the one in which it leaves the list (see Termination), or ''."""
    # not at import time: the registry imports this module
    from staminabench.benchmarks.factory_sim.features import active
    feats = active(spec)
    names = [d.NAME for d, _ in feats]
    if not any(d.termination(spec, p) for d, p in feats[:names.index("buffers")]):
        return ""
    return (" A job that has terminated is not blocked for any station, also in its clean-up before it leaves the "
            "blocked list (see Termination).")


def job_word(n: int) -> str:
    return "1 job" if n == 1 else f"{n} jobs"


class BuffersDef(FeatureDef):
    NAME = "buffers"
    TITLE = "Buffers"
    ADDED = ("The queue of every station now has a capacity, and a job that moves to a station without room is "
             "blocked until there is room")

    def sample_params(self, spec, rnd):
        return {"caps": [rnd.choice(CAPACITIES) for _ in spec.stations], "order": rnd.choice(ORDERS)}

    def param_changes(self, spec, p, rnd):
        order = "PRIORITY" if p["order"] == "FIFO" else "FIFO"
        k = rnd.randrange(len(p["caps"]))
        old = p["caps"][k]
        caps = list(p["caps"])
        caps[k] = rnd.choice([v for v in (old - 1, old + 1) if MIN_CAP <= v <= MAX_CAP])
        station = spec.station_names()[k]
        return [
            ParamChange("order", order, f"When a station has room, {order_summary(order)} is now unblocked first, "
                                        f"instead of {order_summary(p['order'])}"),
            ParamChange("caps", caps, f"The capacity of station {station} is now {job_word(caps[k])} instead of "
                                      f"{job_word(old)}"),
        ]

    def section(self, spec, p):
        caps = and_list([f"{job_word(c)} at station {s}" for s, c in zip(spec.station_names(), p["caps"])])
        count = "The jobs that count toward a station are the jobs in its queue"
        if moves_take_time(spec):
            vehicle = (", also while it waits for a vehicle (`WAIT <job> VEHICLE`, see Transport)"
                       if spec.has("transport") else "")
            until = ("until its move ends, until it terminates or until a REROUTE command gives it a new route (see "
                     "Rerouting)" if spec.has("reroute") else "until its move ends or it terminates")
            count += (" and the jobs that move to it: a job whose move to the station takes time counts toward the "
                      f"station from the moment it passes the check below {until}"
                      f"{vehicle}. When its "
                      "move ends, the job enters the queue of the station whatever the room")
        check = ("before it enters the queue of the station or begins a move that takes time, and before it takes a "
                 "vehicle (see Transport)" if spec.has("transport") else
                 "before it enters the queue of the station or begins a move that takes time" if moves_take_time(spec)
                 else "before it enters the queue of the station")
        preempt = ", and no job can preempt it" if spec.preempts() else ""
        cancel = (" A CANCEL command cancels a blocked job at once, also when it holds a machine (see Cancelling)."
                  if spec.has("cancel") else "")
        ended = ("was unblocked, terminated or got a new route (see Rerouting)" if spec.has("reroute") else
                 "was unblocked or terminated")
        child = ", a child of an S step (see Splitting)" if spec.has("split") else ""
        idle = (" For the machine choice of the dispatch step only, a machine that a blocked job held counts as if its "
                f"last job left it at the tick at which the blocked job {ended}."
                if spec.machine_pick == "IDLE" else "")
        other = (", such as a preempted job, which always enters the queue of its station again," if spec.preempts()
                 else "")
        begin = ("it enters the queue of the station at once or begins its move to the station, by the rules of "
                 "Routes. A job that begins its move then counts toward the station" if moves_take_time(spec) else
                 "it enters the queue of the station at once (see Routes)")
        after = ", after the maintenances end and begin (see Maintenance)" if spec.has("maintenance") else ""
        # Only a move back that goes to an alternate is checked: the station of the operation is the one it left.
        failed = (", also when it failed an inspection and moves back to its operation (see Inspection)"
                  if spec.has("inspection") and spec.has("alternates") else "")
        return "\n\n".join([
            f"The queue of every station has a buffer with a capacity: {caps}. {count}. A station has room when "
            "fewer jobs than its capacity count toward it.",
            "When a job moves to the station of an operation (see Routes), that station is checked, unless it is the "
            "station of the operation that the job started last: a job that moves to the station of that operation enters "
            f"the queue of that station at once, whatever the room. The check comes after the job got its ticks "
            f"left, {check}. When the station has room and no other job is blocked for it, the job passes the check, "
            "and its move goes on. Otherwise the job is blocked for that station: the simulator writes "
            "`BLOCKED <job> <station>`, and the job enters the state `BLOCKED` and joins the tail of the blocked "
            "list of the station. The blocked list of a station holds the jobs blocked for it, in the order in "
            f"which they were blocked.{terminated_text(spec)} A blocked job is in no queue, so that its queue time "
            "does not grow, and it "
            f"keeps its operation and its ticks left. Only these moves are checked: a job that enters a queue in "
            f"another way{other} enters it even when the station has no room, so that more jobs than the capacity "
            "can count toward a station.",
            "A job that is blocked right after its `FINISH` event, in that completion step and without beginning a "
            "wait in between, holds the machine on which it ended its operation for as long as it is "
            f"blocked{failed}. The blocked job is not on the machine: it is not processed{preempt}. The "
            "machine holds no job, so that it is idle (see Factory), but a machine that a blocked job holds does not "
            f"count as idle in the dispatch step, so that no job starts on it.{held_text(spec)}"
            f"{cancel} Any other blocked job, such as a job that a RELEASE command created{child} or a job whose "
            f"wait ended, holds no machine.{idle}",
            f"Right before the dispatch step serves the first station{after}, the blocked jobs are unblocked. The "
            "simulator "
            "takes the stations in the order of the station letters. For each one, as long as the station has room "
            f"and its blocked list is not empty, it unblocks {pick_text(p)}: the job leaves the blocked list, the "
            "simulator writes `UNBLOCKED <job>`, the machine it held, if any, is no longer held, and the job goes on "
            f"with its move at tick t, with the operation and the ticks left it had: {begin}. Then the next job is "
            "unblocked, if the station still has room.",
        ])

    def events(self, spec, p):
        return [Event("BLOCKED", "job, station", "The job was blocked: it waits for room at the station."),
                Event("UNBLOCKED", "job", "The blocked job was unblocked and goes on with its move.")]

    def states(self, spec, p):
        return [("BLOCKED", "it is blocked: it waits for room at the station of its operation (see Buffers)")]

    def move_rules(self, spec, p):
        before = ("before it enters the queue or begins its move" if moves_take_time(spec) else
                  "before it enters the queue")
        return [f"A job that moves to the station of an operation can be blocked instead, {before} (see Buffers)."]

    def step_notes(self, spec, p):
        after = ", and after the maintenances end and begin" if spec.has("maintenance") else ""
        return {"DISPATCH": [f"Before it serves the first station{after}, the blocked jobs are unblocked (see Buffers). "
                             "A machine that a blocked job holds then does not count as idle in this step, so that no "
                             "job starts on it (see Buffers)."],
                "RUN": ["Every blocked job is blocked for tick t: its blocked time grows by 1."]}

    def termination(self, spec, p):
        return ["The job leaves the blocked list it is in, if any, and the machine that it holds as a blocked job, if "
                "any, is no longer held."]

    def job_fields(self, spec, p):
        return ["blocked is the blocked time of the job, the number of ticks in which it was blocked (see Ticks)"]

    def report_lines(self, spec, p):
        return ["A line per station, in the order of the station letters: `BUFFER <station> <blocks> <blocked>`, "
                "where blocks is the number of `BLOCKED` events for the station and blocked is the number of jobs "
                "in its blocked list at the end."]
