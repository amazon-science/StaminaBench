"""Defects (see engine/features/defects.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.recall import cancel_causes
from staminabench.benchmarks.factory_sim.texts import and_list

COUNTS = ("MACHINE", "STATION")
QUEUES = ("HEAD", "TAIL")
EVERY = (3, 4, 5)
ORDINALS = {3: "third", 4: "fourth", 5: "fifth"}


def nth(n: int) -> str:
    """3rd, 4th, 12th and so on."""
    suffix = "th" if n % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def count_text(count: str) -> str:
    return "per machine" if count == "MACHINE" else "per station"


def finish_readers(spec) -> list:
    """The rules of the features in force that act at a `FINISH` event, for the sentence that a defective operation
    ends with one too."""
    promote, cureboost, trace = spec.params("promote"), spec.params("cureboost"), spec.params("trace")
    readers = [
        ("it counts for the progress of the job (see Progress)", spec.has("progress")),
        ("it ends a promotion (see Promotion)", bool(promote) and promote["scope"] == "END"),
        ("it ends a boost (see Cure boost)", bool(cureboost) and cureboost["until"] == "FINISH"),
        ("it ends a trace (see Trace)", bool(trace) and trace["until"] == "FINISH"),
    ]
    return [text for text, on in readers if on]


class DefectsDef(FeatureDef):
    NAME = "defects"
    TITLE = "Defects"
    ADDED = ("Every few operations that end on a machine are now defective, and the job then repeats the operation "
             "before it goes on with its route")
    CROWDS = True  # the place of a repeated job in its queue shows only when the queue holds other jobs

    def sample_params(self, spec, rnd):
        return {"every": rnd.choice(EVERY), "count": rnd.choice(COUNTS), "queue": rnd.choice(QUEUES)}

    def param_changes(self, spec, p, rnd):
        count = "STATION" if p["count"] == "MACHINE" else "MACHINE"
        queue = "TAIL" if p["queue"] == "HEAD" else "HEAD"
        every = rnd.choice([k for k in EVERY if k != p["every"]])
        return [
            ParamChange("count", count, f"Defective operations are now counted {count_text(count)}, instead of "
                                        f"{count_text(p['count'])}"),
            ParamChange("queue", queue, f"A job that repeats a defective operation now enters the queue at its "
                                        f"{queue.lower()}, instead of its {p['queue'].lower()}"),
            ParamChange("every", every, f"Every {ORDINALS[every]} operation that ends is now defective, instead of "
                                        f"every {ORDINALS[p['every']]} one"),
        ]

    def section(self, spec, p):
        return "\n\n".join([self.count_text(p), self.repeat_text(spec, p)] + self.meeting_texts(spec, p))

    def count_text(self, p) -> str:
        k = p["every"]
        if p["count"] == "MACHINE":
            count = ("Every machine counts the operations that end on it: its count is 0 at tick 0 and grows by 1 at "
                     "every `FINISH` event on the machine.")
            each = "on each machine"
        else:
            count = ("Every station counts the operations that end on its machines: its count is 0 at tick 0 and "
                     "grows by 1 at every `FINISH` event on any machine of the station.")
            each = "at each station, on any of its machines"
        return (f"{count} An operation is defective when its `FINISH` event makes the count a multiple of {k}: so "
                f"the {nth(k)}, the {nth(2 * k)} and the {nth(3 * k)} operation that ends {each}, and so on, are "
                "defective. Every "
                "`FINISH` event counts, also that of a repeated operation (see below) and that of a job that "
                "terminates as it leaves the machine. An operation that a job does not end with a `FINISH` event "
                "is not counted.")

    def repeat_text(self, spec, p) -> str:
        place = p["queue"].lower()
        return ("When an operation is defective, the job does not go on with its route. Right after its `FINISH` "
                "event, once the job has left the machine, the simulator writes `DEFECT <job> <machine>`, with the "
                "machine of the `FINISH` event, and the job repeats the operation: it gets all the ticks of the "
                "operation left again, as many as it got when it last moved to the station for the operation (see "
                "Routes), and it enters the queue of the station of the machine again, at "
                f"its {place}, with its `QUEUE` event. It does not take the steps after the operation, and it does "
                "not move to the station: the repeat takes no time and follows none of the rules of a move. While "
                "the job is in the queue or on a machine to repeat the operation, that operation is its operation "
                "(see Routes). When the job ends the repeated operation, it goes on with its route as after any "
                "other operation, unless that operation is defective too: then it repeats it once more. So a job "
                "whose last operation is defective does not finish its route at that `FINISH` event: the simulator "
                "writes `DEFECT` instead of `DONE`, and the job finishes its route when it ends the operation "
                "without a defect. All this happens in the completion step, before the simulator checks the next "
                "machine in machine order (see Ticks).")

    def meeting_texts(self, spec, p) -> list:
        texts = []
        causes = cancel_causes(spec)
        if causes:
            texts.append(f"When {and_list(causes, 'or')}, the job is cancelled right after its `FINISH` event, as "
                         "it leaves the machine, by the rules of those sections: the simulator writes no `DEFECT`, "
                         "and the job does not repeat the operation, also when the operation is defective. Its "
                         "`FINISH` event counts all the same.")
        if spec.has("hold") and spec.param("hold", "busy") != "LEAVE":  # else no held job ends an operation
            free_to, place = spec.param("hold", "free_to").lower(), p["queue"].lower()
            unless = "unless it got a new route while it was in the state `HELD`, " if spec.has("reroute") else ""
            also = ("which is also the place that this section gives" if free_to == place else
                    f"the place that Hold gives a freed job, and not at its {place}, the place that this section gives")
            texts.append("A held job (see Hold) whose operation is defective enters the state `HELD` instead of the "
                         "queue, by the rules of Hold, also when that operation is the last one of its route, so that "
                         "it does not finish its route. When it is freed, it goes on by the rules of Hold as a job "
                         f"that was held instead of entering a queue: {unless}it enters the queue of the station of "
                         f"the operation at its {free_to}, {also}.")
        if spec.has("reroute") and spec.param("reroute", "mode") == "AFTER":
            texts.append("When a REROUTE command has replaced the steps after the operation of a job on a machine "
                         "(see Rerouting) and that operation is defective, the job repeats the operation, and it goes "
                         "on with the new route when it ends the operation without a defect.")
        if spec.has("inspection"):
            texts.append("A job whose operation right before a Q step is defective takes the Q step only when it "
                         "ends the repeated operation without a defect (see Inspection).")
        moves = []
        if spec.has("alternates"):
            moves.append("When the job moved to an alternate for the operation (see Alternates), it repeats the "
                         "operation at that alternate, the station of the machine, with as many ticks as it got when "
                         "it moved there, and the queues are not compared again.")
        if spec.has("buffers"):
            moves.append("The job enters the queue even when the station has no room, and it is not blocked then "
                         "(see Buffers).")
        if spec.has("outsourcing"):
            moves.append("The station does not outsource the job, whatever the length of its queue, because the job "
                         "does not move to it (see Outsourcing). An outsourced operation ends on no machine, so that "
                         "it is never counted and never defective.")
        if moves:
            texts.append(" ".join(moves))
        readers = finish_readers(spec)
        if readers:
            texts.append("The `FINISH` event of a defective operation is a `FINISH` event like every other for the "
                         f"rules of the other sections: {and_list(readers)}.")
        return texts

    def events(self, spec, p):
        return [Event("DEFECT", "job, machine", "The operation that the job ended on the machine was defective.")]

    def queue_entries(self, spec, p):
        return ["when its operation is defective (see Defects)"]

    def head_entries(self, spec, p):
        return ["a job that repeats a defective operation (see Defects)"] if p["queue"] == "HEAD" else []

    def step_notes(self, spec, p):
        return {"FINISH": ["A job whose operation is defective repeats it instead of going on with its route (see "
                           "Defects)."]}

    def finish_exceptions(self, spec, p):
        return ["a job whose last operation is defective (see Defects)"]

    def job_fields(self, spec, p):
        return ["defects is the number of `DEFECT` events of the job"]

    def shape_route(self, gen, p, route, focus):
        """In focus, one more short operation, so that machines end more operations."""
        if focus and gen.chance(0.6):
            return route + [f"{gen.rnd.choice(gen.spec.station_names())}{gen.rnd.randint(1, 2)}"]
        return route
