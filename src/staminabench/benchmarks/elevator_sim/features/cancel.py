"""Cancel (see engine/features/cancel.py)."""

from staminabench.benchmarks.elevator_sim.features.base import LEFT_STATE, Event, FeatureDef, ParamChange

RIDERS = ("NEXT", "FAIL")


class CancelDef(FeatureDef):
    NAME = "cancel"
    TITLE = "Cancel"
    ADDED = "The trip of a passenger can now be cancelled with the new command CANCEL"

    def sample_params(self, spec, rnd):
        return {"riders": rnd.choice(RIDERS)}

    def param_changes(self, spec, p, rnd):
        if p["riders"] == "NEXT":
            return [ParamChange("riders", "FAIL", "A CANCEL command for a rider now fails, instead of letting the "
                                                  "rider alight the next time its car opens")]
        return [ParamChange("riders", "NEXT", "A CANCEL command for a rider now lets the rider alight the next time "
                                              "its car opens, instead of failing")]

    def section(self, spec, p):
        cases = ["A `WAITING` passenger is cancelled at once: the simulator writes `CANCELLED <passenger>`, and the "
                 "passenger terminates in the state `LEFT`. It leaves the waiting line, so that its hall call goes "
                 "off when it was the last passenger of the call (see Hall calls)."]
        if p["riders"] == "NEXT":
            cases.append(
                "A `RIDING` passenger whose cancel is not pending gets a pending cancel. When its car is `OPEN`, "
                "the passenger alights at once: the simulator writes `ALIGHT <passenger> <car>`, the passenger "
                "leaves the car, and it is cancelled (see below). When its car is in any other state, nothing is "
                "written, and the passenger stays a rider of its car, with the same destination, until it alights.")
        if spec.has("errands"):
            cases.append("A passenger who is `AWAY` on its errand (see Errands) is cancelled at once: the simulator "
                         "writes `CANCELLED <passenger>`, and the passenger terminates in the state `LEFT`; it does "
                         "not come back.")
        failed = "no passenger with that name has been created, the passenger has terminated"
        failed += (", the passenger is a rider whose cancel is pending" if p["riders"] == "NEXT" else
                   ", the passenger is `RIDING`")
        cases.append(f"Otherwise, that is when {failed}, or the passenger is in any other state, the simulator writes "
                     "`CANCEL_FAILED <name>`, with the name of the command, and nothing else happens.")
        text = ("A CANCEL command takes effect at its point of the commands step and cancels the trip of the "
                "passenger with that name:\n\n" + "\n".join(f"- {c}" for c in cases))
        if p["riders"] == "NEXT":
            closed = ", also a closed floor (see Closed floors)" if spec.has("floorclose") else ""
            pending = (f"A rider whose cancel is pending alights the next time its car opens, at whatever floor{closed}: it "
                       "alights together with the riders whose destination is that floor, one by one in boarding "
                       "order (see Cars). When that floor is not its destination, the passenger is cancelled right "
                       "after its `ALIGHT` event: the simulator writes `CANCELLED <passenger>`, and the passenger "
                       "terminates in the state `LEFT`. When that floor is its destination, it alights there as a "
                       "rider without a pending cancel does, and its cancel is dropped.")
            if spec.has("service") and spec.param("service", "mode") == "NOW":
                pending += (" A rider whose cancel is pending and who alights before its destination from a car "
                            "that is going out of service is cancelled in the same way, right after its `ALIGHT` "
                            "event, and it does not begin to wait at that floor (see Service).")
            text += "\n\n" + pending
        return text

    def commands(self, spec, p):
        return ["`CANCEL at=<tick> name=<passenger>` cancels the trip of a passenger (see Cancel)."]

    def workload_notes(self, spec, p):
        return ["The name of a CANCEL command is a word of lowercase letters: it may be the name of no passenger, or "
                "the name of a passenger whose CALL command comes later in the file."]

    def events(self, spec, p):
        return [Event("CANCELLED", "passenger", "The trip of the passenger was cancelled."),
                Event("CANCEL_FAILED", "name", "A CANCEL command for the name failed.")]

    def states(self, spec, p):
        return [LEFT_STATE]

    def alight_rules(self, spec, p):
        if p["riders"] == "NEXT":
            return ["A rider whose cancel is pending alights too, whatever the floor (see Cancel)."]
        return []

    def report_lines(self, spec, p):
        return ["`CANCELS <cancelled> <failed>`, where cancelled is the number of `CANCELLED` events and failed the "
                "number of `CANCEL_FAILED` events."]

    def extra_commands(self, gen, p, focus):
        commands = []
        for _ in range(gen.rnd.randint(1, 4) if focus else (1 if gen.chance(0.3) else 0)):
            call = gen.rnd.choice(gen.calls)
            name = gen.new_name() if gen.chance(0.1) else call.name
            # mostly while the passenger waits or rides, sometimes before its CALL or after it terminated
            tick = max(0, call.tick + (gen.rnd.randint(1, 8) if gen.chance(0.8) else gen.rnd.randint(-2, 20)))
            commands.append((tick, f"CANCEL at={tick} name={name}"))
        return commands
