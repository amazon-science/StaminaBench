"""Process limit (see engine/features/maxprocs.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

LIMITS = (3, 4)
MIN_LIMIT, MAX_LIMIT = 2, 5
PICKS = ("FIFO", "PRIORITY")


def pick_text(p) -> str:
    if p["pick"] == "FIFO":
        return "the first process of the hold queue"
    return ("the most urgent process of the hold queue, by its effective priority at that moment, and among equally "
            "urgent ones the first of them in the hold queue")


def pick_summary(pick: str) -> str:
    return {"FIFO": "the first held process", "PRIORITY": "the most urgent held process"}[pick]


class MaxprocsDef(FeatureDef):
    NAME = "maxprocs"
    TITLE = "Process limit"
    ADDED = ("The number of processes admitted at a time is now limited, and a new process beyond the limit is "
             "held until another one terminates")

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice(LIMITS), "pick": rnd.choice(PICKS)}

    def param_changes(self, spec, p, rnd):
        limit = rnd.choice([v for v in (p["limit"] - 1, p["limit"] + 1) if MIN_LIMIT <= v <= MAX_LIMIT])
        pick = "PRIORITY" if p["pick"] == "FIFO" else "FIFO"
        return [ParamChange("limit", limit, f"The process limit is now {limit} instead of {p['limit']}"),
                ParamChange("pick", pick, f"When a process terminates, {pick_summary(pick)} is now admitted instead "
                                          f"of {pick_summary(p['pick'])}")]

    def section(self, spec, p):
        limit = p["limit"]
        fork = spec.has("fork")
        new = "one that a SPAWN command or an F instruction has just created" if fork else (
            "one that a SPAWN command has just created")
        event = "its `ARRIVE` or `FORK` event" if fork else "its `ARRIVE` event"
        waiting = ("A process in the state `MEMWAIT` that never had a block is neither admitted nor held, and a "
                   "swapped-out process stays admitted (see Swapping)." if spec.has("swap") else
                   "A process in the state `MEMWAIT` is neither admitted nor held.")
        memory = (" A new process that needs memory reaches the process limit only when it gets its block, right "
                  "after its `ALLOC` event, whether it waited for memory or not (see Memory). " + waiting
                  if spec.has("memory") else "")
        tail = ", also a child that an F instruction created" if fork else ""
        return "\n\n".join([
            f"The process limit is {limit}: the number of admitted processes is never more than {limit}. A new "
            f"process, {new}, reaches the process limit right after {event}, before it enters the ready "
            f"queue.{memory} The admitted processes are those that passed the limit and have not terminated.",
            f"When the number of admitted processes is less than {limit} and no process is in the state `HELD`, the "
            "new process is admitted, and it goes on to enter the ready queue. Otherwise it is held: the simulator "
            "writes `HOLD <process>`, and the process enters the state `HELD`, at the tail of the hold queue. The "
            "hold queue holds the processes in the state `HELD`, in queue order. A held process that is killed "
            "leaves the hold queue at once, as it leaves the state `HELD`, so that it is never admitted, also not "
            "by the clean-up of a termination that its own clean-up causes (see Termination).",
            "The held processes are admitted whenever a process terminates (see Termination). They are admitted "
            f"one at a time, while the number of admitted processes is less than {limit} and the hold queue is not "
            f"empty. Each time, {pick_text(p)} is admitted: it leaves the hold queue, the simulator writes `ADMIT "
            f"<process>`, and the process enters the ready queue at its tail{tail}.",
        ])

    def events(self, spec, p):
        return [Event("HOLD", "process", "The new process was held by the process limit."),
                Event("ADMIT", "process", "The held process was admitted.")]

    def states(self, spec, p):
        return [("HELD", "it was held by the process limit and has not entered the ready queue yet")]

    def ready_entries(self, spec, p):
        return ["when it is admitted after it was held"]

    def step_notes(self, spec, p):
        return {"COMMANDS": ["The process limit can hold a new process before it enters the ready queue (see Process "
                             "limit)."],
                "RUN": ["Every process in the state `HELD` waits for tick t in the hold queue: its held time grows by "
                        "1."]}

    def termination(self, spec, p):
        return ["The held processes are admitted while the limit allows it (see Process limit). A process that was "
                "held left the hold queue when it was killed."]

    def proc_fields(self, spec, p):
        return ["held is its held time, the number of ticks it waited in the state `HELD`"]
