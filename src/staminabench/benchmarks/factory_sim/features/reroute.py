"""Rerouting (see engine/features/reroute.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.recall import cancel_causes
from staminabench.benchmarks.factory_sim.texts import and_list, ticks_text

MODES = ("NOW", "AFTER")


class RerouteDef(FeatureDef):
    NAME = "reroute"
    TITLE = "Rerouting"
    ADDED = "Jobs can now get a new route with the new command REROUTE"

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        if p["mode"] == "NOW":
            return [ParamChange("mode", "AFTER", "A job on a machine that gets a new route now ends its operation "
                                                 "first, instead of leaving the machine at once")]
        return [ParamChange("mode", "NOW", "A job on a machine that gets a new route now leaves the machine at once, "
                                           "instead of ending its operation first")]

    def last_operation(self, spec, p) -> str:
        """The sentence on the last operation of a job that started an operation and did not end it."""
        examples = ((["a job that left its machine for a new route"] if p["mode"] == "NOW" else [])
                    + (["a job that was preempted"] if spec.preempts() else []))
        such = f", such as the operation of {' or of '.join(examples)}" if examples else ""
        return f" The last operation of a job is the last one that it started, also when it did not end it{such}."

    def section(self, spec, p):
        from staminabench.benchmarks.factory_sim.describe import moves_take_time  # describe imports the features
        transport = spec.has("transport")
        hold = spec.params("hold")
        vehicle = " or for a vehicle (`WAIT <job> VEHICLE`)" if transport else ""
        nexts = ((["that of a blocked job is the operation it is blocked for (see Buffers)"] if spec.has("buffers")
                  else [])
                 + ([f"that of a job that waits for a move (`WAIT <job> MOVE`){vehicle} is the operation whose "
                     "station it moves to"] if moves_take_time(spec) else []))
        moving = "".join(f", {'and ' if i == len(nexts) - 1 else ''}{n}" for i, n in enumerate(nexts))
        held = (" The next operation of a job in the state `HELD` that would enter the queue of the station of its "
                "operation if it were freed (see Hold) is that operation." if hold else "")
        takes = "needs a vehicle (see Transport)" if transport else f"takes {ticks_text(spec.transfer)}"
        moves = (" As for every move, what counts is the station of the last operation of the job, not the station "
                 "of the queue it left: the job enters the queue of the station of the new operation at once only "
                 "when it has not started an operation yet or when that station is the station of its last "
                 f"operation, and otherwise its move {takes}, even when it left the queue of that same station."
                 + self.last_operation(spec, p) if moves_take_time(spec) else "")
        held_queued = (" A held job in a queue leaves it too, and enters the state `HELD` instead of going on with its "
                       "route (see Hold)." if hold and hold["queued"] == "STAY" else "")
        queued = ("- A job in a queue: the new route replaces its next operation and every step after it. The job "
                  "leaves its queue and goes on with its route: it takes the first step of the new route, so that it "
                  "moves to the station of the first operation of the new route, with all the ticks of that "
                  f"operation left (see Routes).{moves}{held_queued}")
        blocked = [self.blocked_bullet(spec)] if spec.has("buffers") else []
        if p["mode"] == "NOW":
            causes = cancel_causes(spec)
            pending = (f" When {and_list(causes, 'or')}, the job is cancelled as it leaves the machine, right after "
                       "the `REROUTE` event and before its route changes, and it does not go on." if causes else "")
            busy = ("- A job on a machine leaves the machine at once, without an event of its own, and the progress "
                    f"of its operation is lost.{pending} Then the new route replaces its next operation, the one it "
                    "was on the machine for, and every step after it, and the job goes on with its route as a job in "
                    "a queue does.")
        else:
            again = (" When it is preempted before it ends its operation, it keeps that operation: it enters the queue "
                     "of its station as every preempted job does (see Dispatching rule), and when it ends that "
                     "operation, it goes on with the new route." if spec.preempts() else "")
            busy = ("- A job on a machine: the new route replaces every step after its operation. The job stays on "
                    f"the machine, and when it ends its operation, it goes on with the new route.{again}")
        waiting = ("- A waiting job: the new route replaces its next operation and every step after it. The job keeps "
                   "waiting, and when its wait ends, it goes on with the new route.")
        if spec.has("fixtures"):
            waiting += " A job that waits for a fixture stays in the wait queue of its type (see Fixtures)."
        if moves_take_time(spec):
            waiting += (" A job that waits for a move no longer moves to the station it was moving to: its wait ends "
                        "at the same tick, but as a wait that is not for a move, so that when it wakes, it goes on "
                        "with its route and moves to the station of the first operation of the new route from the "
                        "station of the operation it started last (see Routes).")
            if transport:
                waiting += (" A job that waits for a vehicle no longer moves to the station it was moving to either: "
                            "it stays in the vehicle queue and takes a vehicle as before, with its `LOAD` and `WAIT "
                            "<job> MOVE` events (see Transport), and the wait for its move ends at the tick that "
                            "Transport gives, but as a wait that is not for a move, with the same effect when it "
                            "wakes.")
            waiting += (" A job whose wait became in this way a wait that is not for a move has taken no step of the "
                        "new route, so that a later REROUTE command replaces the new route from its first operation "
                        "on.")
        held_bullet = (["- A job in the state `HELD` keeps its state, and the new route replaces its next operation "
                        "and every step after it. When it is freed, it goes on with its route, also when it would "
                        "have entered the queue of the station of its operation: such a job then takes the first step "
                        "of the new route (see Hold)."] if hold else [])
        untaken = ((["a job that was held instead of going on with its route after it ended an operation (see Hold)"]
                    if hold and (hold["busy"] == "FINISH" or spec.has("outsourcing")) else [])
                   + (["a job whose operation is outsourced (see Outsourcing)"] if spec.has("outsourcing") else []))
        such = (" A job has steps before its next operation that it has not taken yet when it has taken the step of "
                "an operation but not the step after it, and that step is not an operation: for example "
                f"{and_list(untaken, 'or')}." if untaken else "")
        before = ("The new route never replaces a step that comes before the next operation: every step of the route "
                  "of the job before its next operation stays in its route, those that the job has taken and those "
                  "that it has not taken yet. When the job goes on with its route, it takes the steps that it has not "
                  f"taken yet before the steps of the new route.{such}")
        rest = "Nothing else of the job changes."
        if spec.has("fixtures"):
            rest += (" In particular, it keeps the fixtures it holds: a fixture that no later step of its route "
                     "returns is returned when the job terminates (see Termination).")
        return "\n\n".join([
            "A REROUTE command gives a job a new route. When no job of that name has been created, or the job has "
            "terminated, the simulator writes `REROUTE_FAILED <job>`, and nothing else happens. Otherwise the "
            "simulator writes `REROUTE <job>`, and the new route replaces a part of the route of the job, which "
            "depends on its state, as below.",
            "The next operation of a job in a queue or on a machine is its operation (see Routes)" + moving + "."
            + held + " For a job in any other state, the next operation is the first operation of its route after "
            "the steps that it has taken. When no operation is left in its route after those steps, the new route "
            "comes after the whole route of the job instead of replacing a part of it. " + before,
            "\n".join([queued] + blocked + [busy, waiting] + held_bullet + [
                       "- A job in any other state keeps its state, and the new route replaces its next operation and "
                       "every step after it."]),
            rest,
        ])

    def blocked_bullet(self, spec) -> str:
        alternate = (" The queue of the station of the new operation is compared with the queue of its alternate (see "
                     "Alternates)." if spec.has("alternates") else "")
        outsource = (" When the job is about to enter the queue of the station, the station can outsource it (see "
                     "Outsourcing)." if spec.has("outsourcing") else "")
        held = (" A held job that is blocked also leaves the blocked list, and it then enters the state `HELD` instead "
                "of going on with its route (see Hold)." if spec.has("hold") else "")
        return ("- A blocked job (see Buffers): the new route replaces its next operation and every step after it. The "
                "job leaves the blocked list at once, without an `UNBLOCKED` event, and the machine that it holds as a "
                "blocked job, if any, is no longer held. Then it goes on with its route as a job in a queue does: it "
                "takes the first step of the new route, so that it moves to the station of the first operation of the "
                "new route, with all the ticks of that operation left, not the ticks left it had. This is a new move, "
                f"by every rule of a move.{alternate} The station that the job moves to is checked by the rules of "
                "Buffers, also when it is the station that the job was blocked for, so that the job can be blocked "
                f"again; it then holds no machine.{outsource}{held}")

    def commands(self, spec, p):
        return ["`REROUTE at=<tick> name=<job> route=<route>` gives a job a new route (see Rerouting)."]

    def workload_notes(self, spec, p):
        fixtures = " and has no F or R step" if spec.has("fixtures") else ""
        return ["The name of a REROUTE command can be a name that no RELEASE command has. The route of a REROUTE "
                f"command has the form of a route{fixtures}."]

    def events(self, spec, p):
        return [Event("REROUTE", "job", "The job got a new route."),
                Event("REROUTE_FAILED", "job", "A REROUTE command could not give the job a new route.")]

    def queue_exits(self, spec, p):
        return ["when it gets a new route (see Rerouting)"]

    def new_route(self, gen) -> str:
        route = [gen.operation()]
        for _ in range(gen.rnd.randint(0, 2)):
            if gen.chance(0.25):
                route.append(gen.cure())
            route.append(gen.operation())
        if gen.spec.has("inspection") and gen.chance(0.4):
            route = gen.insert(route, gen.rnd.choice(gen.gaps(route)), "Q")
        return ",".join(route)

    def extra_commands(self, gen, p, focus):
        commands = []
        for _ in range(gen.rnd.randint(1, 3) if focus else (1 if gen.chance(0.5) else 0)):
            tick, name, _, _ = gen.rnd.choice(gen.releases)
            if gen.chance(0.1):
                name = gen.new_name()
            elif gen.spec.has("replace") and gen.chance(0.2):
                name += "r"
            t = tick + gen.rnd.randint(0, 15)
            commands.append((t, f"REROUTE at={t} name={name} route={self.new_route(gen)}"))
        return commands
