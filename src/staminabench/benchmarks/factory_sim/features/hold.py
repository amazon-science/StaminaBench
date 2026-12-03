"""Holding (see engine/features/hold.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.recall import cancel_causes, progress_text
from staminabench.benchmarks.factory_sim.texts import and_list

QUEUED_MODES = ("LEAVE", "STAY")
BUSY_MODES = ("FINISH", "LEAVE")  # a job on a machine that is held ends its operation first, or leaves it at once
PLACES = ("HEAD", "TAIL")
# The rules of other features that count the jobs of a queue or look at them, which count a held job in a queue too.
QUEUE_COUNTS = (("qtime", "the queue-time check (see Queue time)"),
                ("buffers", "the room of a station (see Buffers)"),
                ("alternates", "the comparison of the queues (see Alternates)"),
                ("kanban", "the kanban limit (see Kanban)"),
                ("reserve", "the `RESERVE` line of the report (see Reserve)"),
                ("outsourcing", "the overload of a station (see Outsourcing)"))


def queue_reasons(spec, p) -> str:
    """The reasons for which a held job can be about to enter a queue, for the specification in force."""
    if p["busy"] == "LEAVE":  # a held job is never on a machine
        return ""
    reasons = (["a preemption"] if spec.preempts() else []) + (["a recall"] if spec.has("recall") else [])
    return f", such as {and_list(reasons, 'or')}" if reasons else ""


def held_places(spec, machines: bool = True) -> list:
    """The places in which a held job can be outside the state `HELD`, by the parameters of Hold in force: in a queue
    when a queued job that is held stays in it, and, when `machines`, on a machine when a job on a machine that is held
    ends its operation first. Under the other values a held job is never in a queue, or never on a machine."""
    p = spec.params("hold")
    return ((["in a queue"] if p["queued"] == "STAY" else [])
            + (["on a machine"] if machines and p["busy"] != "LEAVE" else []))


def moves_on_text(spec) -> str:
    """The sentence on the moves that a held job still makes, or ''."""
    moves = [text for text, on in (("launched from the release queue (see Cadence)", spec.has("cadence")),
                                   ("admitted from the waitlist (see WIP limit)", spec.has("conwip")),
                                   ("unblocked (see Buffers)", spec.has("buffers"))) if on]
    if not moves:
        return ""
    text = (f" But a held job that is {and_list(moves, 'or')} moves on to the station of its operation as any other "
            "job does then, and it enters the state `HELD` instead of the queue of that station, by the rule above.")
    from staminabench.benchmarks.factory_sim.describe import moves_take_time  # describe imports the features
    if spec.has("buffers") and moves_take_time(spec):
        begins = ("it takes a vehicle or waits for one (see Transport)" if spec.has("transport") else
                  "the simulator writes `WAIT <job> MOVE`")
        text += (" When the move of a held job that is unblocked takes time (see Routes), the job begins its move "
                 f"as any other job does: {begins}. It enters the state `HELD` only when its wait for the move "
                 "ends, by the rule below.")
    return text


class HoldDef(FeatureDef):
    NAME = "hold"
    TITLE = "Hold"
    ADDED = "Jobs can now be held and freed with the new commands HOLD and FREE"

    def sample_params(self, spec, rnd):
        return {"queued": rnd.choice(QUEUED_MODES), "busy": rnd.choice(BUSY_MODES), "free_to": rnd.choice(PLACES)}

    def param_changes(self, spec, p, rnd):
        if p["queued"] == "LEAVE":
            queued = ParamChange("queued", "STAY", "A queued job that is held now stays in its queue, instead of "
                                                   "leaving it")
        else:
            queued = ParamChange("queued", "LEAVE", "A queued job that is held now leaves its queue, instead of "
                                                    "staying in it")
        if p["busy"] == "FINISH":
            busy = ParamChange("busy", "LEAVE", "A job on a machine that is held now leaves the machine at once, "
                                                "instead of ending its operation first")
        else:
            busy = ParamChange("busy", "FINISH", "A job on a machine that is held now ends its operation first, "
                                                 "instead of leaving the machine at once")
        new = "TAIL" if p["free_to"] == "HEAD" else "HEAD"
        free_to = ParamChange("free_to", new, f"A freed job that enters a queue now goes to its {new.lower()}, "
                                              f"instead of its {p['free_to'].lower()}")
        return [queued, busy, free_to]

    def section(self, spec, p):
        from staminabench.benchmarks.factory_sim.describe import moves_take_time  # describe imports the features
        stay = p["queued"] == "STAY"
        leaves = p["busy"] == "LEAVE"
        place = p["free_to"].lower()
        causes = cancel_causes(spec)
        finish = ("" if leaves else
                  " When it ends an operation, the simulator writes `FINISH` as usual, and the job enters the state "
                  "`HELD` instead of going on with its route, unless that operation was the last one of its route: "
                  "then it finishes its route as usual.")
        outsourced = (" This holds also when the wait of an outsourced operation ends (see Outsourcing), also when "
                      "that operation is the last one of its route: the job enters the state `HELD`, and it finishes "
                      "its route only when it is freed, with its `DONE` event right after its `FREED` event."
                      if spec.has("outsourcing") else "")
        replacement = (" A replacement (see Replacement) is not held when it is created, also when the job that it "
                       "replaces was held." if spec.has("replace") else "")
        held = ("A HOLD command holds a job, and a FREE command frees it. A job is held from the HOLD command that "
                "holds it until the FREE command that frees it, or until it terminates; a terminated job is not "
                f"held.{replacement} A held job never starts an operation. Being held does not change its priority, "
                "its route or its "
                "operation. The rules of being held are these:\n\n"
                "- Whenever a held job would enter a queue, for any reason" + queue_reasons(spec, p) + ", it enters "
                "the state `HELD` instead: the simulator writes no `QUEUE`, and the job is in no queue. The rest of "
                "the rule that would make it enter the queue still applies, such as what becomes of the progress of "
                "its operation.\n"
                "- A held job never goes on with its route: whenever it would, it enters the state `HELD` instead."
                + finish + moves_on_text(spec) + "\n"
                "- When the wait of a held job ends, the job does not wake: the simulator writes no `WAKE`, and the "
                "job enters the state `HELD` (see Jobs)." + outsourced + "\n\n"
                "A job in the state `HELD` is in no queue, on no machine, and does not wait; it stays in that state "
                "until it is freed or terminates.")
        never = "neither starts its operation nor preempts a job" if spec.preempts() else "never starts its operation"
        counts = [text for name, text in QUEUE_COUNTS if spec.has(name)]
        such = f", such as {and_list(counts)}" if counts else ""
        queued = ("A queued job stays in its queue, in the state `QUEUED`, at its place in queue order, and its queue "
                  "time grows in the run step as that of every queued job. The rule order of its queue leaves it out "
                  f"(see Dispatching rule), so that it {never}. Only the rule order leaves it out: every other rule "
                  f"that counts the jobs of a queue or looks at them takes it as a job of its queue{such}." if stay else
                  "A queued job leaves its queue and enters the state `HELD`.")
        if leaves:
            ended = (f" When {and_list(causes, 'or')}, the job is cancelled right after its `HELD` event instead, and "
                     "it does not enter the state `HELD`." if causes else "")
            events = "no `FINISH` and no `PREEMPT`" if spec.preempts() else "no `FINISH`"
            busy = ("A job on a machine leaves the machine at once, before it ends its operation, so that the machine "
                    f"is idle from then on, and enters the state `HELD`: the simulator writes {events}. "
                    f"{progress_text(spec)}{ended}")
        else:
            busy = "A job on a machine stays on it and is processed as usual until it leaves the machine."
        hold = ("When no job of the name of a HOLD command has been created, or the job has terminated, or it is "
                "already held, the simulator writes `HOLD_FAILED <job>`, and nothing else happens. Otherwise the "
                f"simulator writes `HELD <job>`, and the job is held from then on. {queued} {busy} A waiting job "
                "keeps waiting. A job in any other state keeps its state. The rules above apply to the job from then "
                "on.")
        moves = moves_take_time(spec)
        entries = (["a job that left its queue when it was held"] if not stay else []) + (
            ["a job that left its machine when it was held"] if leaves else [])
        entries.append("a job that was held instead of entering a queue")
        if moves:
            entries.append("a job whose wait for a move ended while it was held")
        woke = "a job whose wait for a reason other than a move ended" if moves else "a job whose wait ended"
        reroute = spec.has("reroute")
        route_jobs = ((["a job that was held instead of going on with its route"] if not leaves or reroute else [])
                      + [f"{woke} while it was held"]
                      + (["a job that got a new route while it was in the state `HELD` (see Rerouting)"]
                         if reroute else []))
        unless = ", unless it got a new route while it was in the state `HELD`" if reroute else ""
        turned = (" A wait for a move that a REROUTE command turned into a wait that is not for a move (see "
                  "Rerouting) counts here as a wait for a reason other than a move, although its `WAIT` event "
                  "has the reason `MOVE`." if reroute and moves else "")
        if p["free_to"] == "HEAD":
            places = (" A job that goes on with its route when it is freed enters the queues of its route by the rules "
                      "of Routes and Queues, as a job that was not held: being freed does not put it at the head of a "
                      "queue.")
        else:
            places = ""
            heads = ((["a preemption"] if spec.preempts() and spec.preempted_to == "HEAD" else [])
                     + (["a recall"] if spec.has("recall") and spec.param("recall", "to") == "HEAD" else [])
                     + (["a breakdown of its machine"] if spec.has("breakdowns")
                        and spec.param("breakdowns", "mode") == "HEAD" else []))
            if heads and not leaves:
                places = (" A job that enters a queue when it is freed goes to its tail also when it was held instead "
                          f"of entering a queue after {and_list(heads, 'or')}, which would have put it at the head "
                          "(see Queues).")
            firsts = ((["a replacement that enters a queue for the first time"]
                       if spec.has("replace") and spec.param("replace", "queue") == "HEAD" else [])
                      + (["a child of an S step that enters a queue for the first time"]
                         if spec.has("split") and spec.param("split", "queue") == "HEAD" else [])
                      + (["a job that enters a queue for the first time after it failed an inspection"]
                         if spec.has("inspection") and spec.param("inspection", "rework") == "HEAD" else []))
            if firsts:
                places += (f" A freed job still goes to the head of the queue when it is {and_list(firsts, 'or')} "
                           "(see Queues).")
        free = ("When no job of the name of a FREE command has been created, or the job is not held, the simulator "
                "writes `FREE_FAILED <job>`, and nothing else happens. Otherwise the simulator writes `FREED <job>`, "
                "and the job is no longer held. A job in the state `HELD` goes on at once from where it was held: "
                f"{and_list(entries, 'or')} enters the queue of the station of its operation, at its {place}, with "
                f"its `QUEUE` event{unless}; {and_list(route_jobs, 'or')} goes on with its route.{turned}{places}"
                + (" A held job in a queue stays at its place in the queue, and the rule order includes it again."
                   if stay else "")
                + (" A waiting job stays as it is, and goes on as usual when its wait ends." if leaves else
                   " A job on a machine or waiting stays as it is, and goes on as usual when it leaves the machine or "
                   "its wait ends."))
        others = []
        if spec.has("cancel"):
            others.append("A CANCEL command cancels a held job as any other job, also in the state `HELD` (see "
                          "Cancelling).")
        if spec.has("maxflow"):
            others.append("A held job expires as any other job, also in the state `HELD` (see Maximum flow time).")
        if causes and not leaves:
            others.append(f"When {and_list(causes, 'or')}, a held job on a machine is cancelled right after the event "
                          "with which it leaves the machine, and it does not enter the state `HELD`.")
        if spec.has("fixtures"):
            others.append("A held job keeps the fixtures it holds. A held job in the wait queue of a fixture type "
                          "stays in it, and when it takes a fixture, its wait ends while it is held: it holds the "
                          "fixture and enters the state `HELD`.")
        return "\n\n".join([held, hold, free] + ([" ".join(others)] if others else []))

    def commands(self, spec, p):
        return ["`HOLD at=<tick> name=<job>` holds a job (see Hold).",
                "`FREE at=<tick> name=<job>` frees a held job (see Hold)."]

    def workload_notes(self, spec, p):
        return ["The name of a HOLD or FREE command can be a name that no RELEASE command has."]

    def finish_exceptions(self, spec, p):
        return ["a held job whose outsourced last operation ends (see Hold)"] if spec.has("outsourcing") else []

    def events(self, spec, p):
        return [Event("HELD", "job", "The job was held."),
                Event("HOLD_FAILED", "job", "A HOLD command could not hold the job."),
                Event("FREED", "job", "The job was freed."),
                Event("FREE_FAILED", "job", "A FREE command could not free the job.")]

    def states(self, spec, p):
        return [("HELD", "it is held and is in no queue, on no machine and not waiting (see Hold)")]

    def wake_rules(self, spec, p):
        return ["A held job does not wake (see Hold): the simulator writes no `WAKE`, and the job enters the state "
                "`HELD`."]

    def queue_entries(self, spec, p):
        return ["when it is freed (see Hold)"]

    def head_entries(self, spec, p):
        return (["a job that enters it when it is freed, without going on with its route (see Hold)"]
                if p["free_to"] == "HEAD" else [])

    def queue_exits(self, spec, p):
        return ["when it is held"] if p["queued"] == "LEAVE" else []

    def order_rules(self, spec, p):
        if p["queued"] == "LEAVE":
            return []
        preempts = " or preempts a job" if spec.preempts() else ""
        return ["The rule order of a queue leaves out the held jobs in it (see Hold): it is the rule order of the "
                "other jobs of the queue, as if the held jobs were not in it. When a queue holds only held jobs, no "
                f"job of it starts its operation{preempts}."]

    def extra_commands(self, gen, p, focus):
        commands = []
        for _ in range(gen.rnd.randint(1, 3) if focus else (1 if gen.chance(0.5) else 0)):
            tick, name, _, _ = gen.rnd.choice(gen.releases)
            if gen.chance(0.1):
                name = gen.new_name()
            # Often at or right after its release, when the job is likely queued with others.
            at = max(0, tick + (gen.rnd.randint(0, 2) if gen.chance(0.5) else gen.rnd.randint(-1, 12)))
            commands.append((at, f"HOLD at={at} name={name}"))
            if gen.chance(0.98):
                free = at + gen.rnd.randint(1, 10)
                commands.append((free, f"FREE at={free} name={name}"))
        if gen.chance(0.2 if focus else 0.05):
            tick, name, _, _ = gen.rnd.choice(gen.releases)
            at = tick + gen.rnd.randint(0, 10)
            commands.append((at, f"FREE at={at} name={name}"))
        return commands
