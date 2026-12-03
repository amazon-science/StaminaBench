"""Floorclose (see engine/features/floorclose.py)."""

from staminabench.benchmarks.elevator_sim.features.base import LEFT_STATE, Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list, stop_exceptions

WAITING = ("LEAVE", "KEEP")
RIDERS = ("NEAREST", "LOBBY")


def target_text(spec, p) -> str:
    if p["riders"] == "LOBBY":
        return "the lobby"
    may = (" that the passenger may travel to (see Lockout)" if spec.has("lockout")
           and spec.param("lockout", "check") != "FROM" else "")
    return (f"the open floor{may} nearest to its old destination, and the lower one when two such floors are equally "
            "near")


def back_on_text(spec) -> str:
    """The ways in which a hall call comes on again without a CALL event, as waiting passengers count again."""
    text = ("when a floor opens again and passengers who wait at its floor in its direction count again (see Closed "
            "floors)")
    if spec.has("redirect") and spec.param("redirect", "same") == "KEEP":
        text += (", or when a GOTO command gives a passenger who waits at its floor in its direction, and keeps its "
                 "place there, an open floor as its destination (see Redirect)")
    return text


class FloorcloseDef(FeatureDef):
    NAME = "floorclose"
    TITLE = "Closed floors"
    ADDED = "Floors can now be closed and opened again with the new commands CLOSEFLOOR and OPENFLOOR"
    RESTRICTS_BOARDING = True

    def sample_params(self, spec, rnd):
        return {"waiting": rnd.choice(WAITING), "riders": rnd.choice(RIDERS)}

    def param_changes(self, spec, p, rnd):
        waiting = ParamChange("waiting", "KEEP", "The passengers who wait at a floor when it closes now keep "
                                                 "waiting there, instead of leaving") if p["waiting"] == "LEAVE" else \
            ParamChange("waiting", "LEAVE", "The passengers who wait at a floor when it closes now leave, instead of "
                                            "waiting there")
        riders = ParamChange("riders", "LOBBY", "A rider bound for a closed floor now travels to the lobby, instead "
                                                "of the nearest open floor") if p["riders"] == "NEAREST" else \
            ParamChange("riders", "NEAREST", "A rider bound for a closed floor now travels to the nearest open "
                                             "floor, instead of the lobby")
        return [waiting, riders]

    def section(self, spec, p):
        leave = p["waiting"] == "LEAVE"
        shut = ("the simulator writes `SHUT_OUT <passenger> <floor>`, with the floor, and the passenger terminates in "
                "the state `LEFT`; it leaves the waiting line, so that its hall call goes off when it was the last "
                "passenger of the call (see Hall calls)")
        head = ("Every floor is open at tick 0. A CLOSEFLOOR command closes a floor, and an OPENFLOOR command opens "
                "it again; each takes effect at its point of the commands step. When a CLOSEFLOOR command names the "
                "lobby or a floor that is closed, the simulator writes `CLOSEFLOOR_FAILED <floor>`, and nothing else "
                "happens. Otherwise the simulator writes `CLOSEFLOOR <floor>`, and the floor is closed. "
                + (f"Then every passenger who waits at that floor leaves, one by one in waiting order: {shut}."
                   if leave else "The passengers who wait at that floor keep waiting there.")
                + " When an OPENFLOOR command names a floor that is not closed, the simulator writes "
                "`OPENFLOOR_FAILED <floor>`, and nothing else happens. Otherwise the simulator writes `OPENFLOOR "
                "<floor>`, and the floor is open again.")
        arrive = ("A passenger who begins to wait at a closed floor, whatever the reason, leaves at once, right "
                  f"after its `CALL` event: {shut}.")
        if spec.has("balk"):
            arrive += " A passenger who balks right after its `CALL` event (see Balk) balks and does not leave in this way."
        if spec.has("doortime") and spec.param("doortime", "reopen") == "ON":
            arrive += (" A passenger who leaves in this way does not make a `CLOSING` car reopen (see Doortime): it "
                       "has left before that rule looks at it.")
        who = ("The waiting passengers whose destination is a closed floor" if leave else
               "The passengers who wait at a closed floor and the waiting passengers whose destination is a closed "
               "floor")
        count = (f"{who} do not count for hall calls (see Hall calls), and they may not board a car (see Cars). They "
                 "stay in the waiting line with their waiting numbers, and they count again from the moment the floor "
                 "is open again. "
                 + ("They take the stairs by the rules of Stairs as any waiting passenger does, and a walking "
                    "passenger arrives at its destination when its walk ends, whether that floor is closed then or "
                    "not (see Stairs): the rules of this section on riders whose destination is closed do not act on "
                    "a walking passenger. " if spec.has("stairs") else "")
                 + "When a floor closes"
                 + (", and when a GOTO command gives a waiting passenger a closed floor as its destination (see "
                    "Redirect)" if spec.has("redirect") else "")
                 + ", the hall calls that go off as their passengers no longer count lose their cars at once, as "
                 "part of that command, before the next command of the step takes effect: a CALL command right after "
                 "it that puts such a call on again finds the call assigned to no car (see Hall calls).")
        after = "After the commands of tick t"
        if spec.has("errands"):
            after += " and after the passengers who come back from their errands at tick t (see Errands)"
        bound = ("a rider bound for a floor that a CLOSEFLOOR command closed"
                 + (" and a rider that a GOTO command sent to a closed floor (see Redirect)" if spec.has("redirect")
                    else ""))
        reroute = (f"{after}, at the end of the commands step, every rider whose destination is a closed floor, such "
                   f"as {bound}, gets a new destination, one by one in car order and, within a car, in boarding "
                   f"order: {target_text(spec, p)}. The simulator writes `REROUTE <passenger> <floor>`, with its new "
                   "destination. When its car is `OPEN` at that floor, the passenger alights at once: the simulator "
                   "writes `ALIGHT <passenger> <car>`, and it arrives at its destination as a rider who alights there "
                   "when the car opens. A car that is `IDLE` at that floor opens its door there in the departure step "
                   "(see Ticks)" + (", unless it is under recall away from the recall floor (see Fire): the rule "
                                    "of that step on cars under recall comes first, and the car departs toward the "
                                    "recall floor with the rider"
                                    if spec.has("fire") and not spec.has("redirect") else "") + ".")
        but = ", but for the exceptions that Cars names" if stop_exceptions(spec) else ""
        cars = (f"A moving car never stops at a closed floor{but} (see Cars). A car that is not moving can open its door at "
                "a closed floor by the rules of the other sections, and its riders alight there by the rules of "
                "Cars; a rider who alights there before its destination begins to wait there, and so leaves at once"
                + (", but a rider whose cancel is pending (see Cancel) and who alights there before its destination "
                   "is cancelled right after its `ALIGHT` event instead, and does not begin to wait there"
                   if spec.has("cancel") and spec.param("cancel", "riders") == "NEXT" else "") + ".")
        return "\n\n".join([head, arrive + " " + count, reroute, cars])

    def commands(self, spec, p):
        return ["`CLOSEFLOOR at=<tick> floor=<floor>` closes a floor (see Closed floors).",
                "`OPENFLOOR at=<tick> floor=<floor>` opens a closed floor again (see Closed floors)."]

    def workload_notes(self, spec, p):
        return [f"The floor of a CLOSEFLOOR or OPENFLOOR command is a floor of the building, 0 to {spec.top()}."]

    def events(self, spec, p):
        return [Event("CLOSEFLOOR", "floor", "The floor was closed."),
                Event("CLOSEFLOOR_FAILED", "floor", "A CLOSEFLOOR command could not close the floor."),
                Event("OPENFLOOR", "floor", "The floor was opened again."),
                Event("OPENFLOOR_FAILED", "floor", "An OPENFLOOR command named a floor that is not closed."),
                Event("SHUT_OUT", "passenger, floor", "The passenger left the closed floor."),
                Event("REROUTE", "passenger, floor", "The rider, bound for a closed floor, got the floor as its new "
                                                     "destination.")]

    def states(self, spec, p):
        return [LEFT_STATE]

    def passenger_rules(self, spec, p):
        return ["A passenger who begins to wait at a closed floor leaves at once, right after its `CALL` event (see "
                "Closed floors)."]

    def call_rules(self, spec, p):
        rule = ("While a floor is closed, the passengers who wait at it and the waiting passengers whose destination "
                "is it do not count for hall calls: the hall call of a floor in a direction is on only while at "
                "least one passenger who counts waits there in that direction, and its first passenger is the first "
                "passenger who counts in the waiting line of the floor in that direction (see Closed floors). The "
                "passengers of a call are the passengers who count and wait at its floor in its direction: every rule "
                "that speaks of the passengers of a call, of the passengers who wait in it or of a passenger who "
                "waits in it means only these, and a passenger who does not count is a passenger of no call.")
        named = [t for t, on in (("Patience", spec.has("patience") and spec.param("patience", "counts") ==
                                  "UNASSIGNED"), ("Repress", spec.has("repress"))) if on]
        if named:
            rule += (f" The rules of {' and '.join(named)} that speak of the hall call of a waiting passenger, the "
                     "call of its floor in its direction, mean that call also for a passenger who does not count, "
                     "whether the call is on or off and whatever car it has.")
        return [rule]

    def stop_rules(self, spec, p):
        others = []
        if spec.has("service") and spec.param("service", "mode") == "NOW":
            others.append("the rule of Service for a moving car that is going out of service")
        if spec.has("inspection"):
            others.append("the rule of Inspection")
        if spec.has("parking") and spec.param("parking", "arrive") == "OPEN":
            others.append("the rule of Parking")
        if spec.has("downpeak") and spec.param("downpeak", "arrive") == "OPEN":  # the lobby, of Up-peak, never closes
            others.append("the rule of Down-peak")
        such = f", such as {and_list(others)}" if others else ""
        text = ("A moving car that reaches a closed floor (see Closed floors) never stops there, whatever the reasons "
                f"to stop and the rules of the other sections that make a car stop at the floor it reaches{such}: it "
                "goes on when it has work beyond the floor in its direction, and halts there otherwise.")
        for exception in stop_exceptions(spec):
            text += f" But {exception}, also when that floor is closed."
        if spec.has("service") and spec.param("service", "mode") == "NOW":
            text += (" A car that is going out of service and passes a closed floor in this way stops at the next "
                     "floor that it reaches after it that is open.")
        return [text]

    def boarding_rules(self, spec, p):
        return ["A passenger who waits at a closed floor, or whose destination is a closed floor, may not board a car "
                "(see Closed floors)."]

    def departure_rules(self, spec, p):
        if spec.has("redirect"):
            return []
        return ["When one of its riders has its floor as its destination, it opens its door at its floor (see Cars "
                "and Closed floors)."]

    def step_notes(self, spec, p):
        return {"COMMANDS": ["At the end of the commands step, the riders whose destination is a closed floor get a "
                             "new destination (see Closed floors)."]}

    def report_lines(self, spec, p):
        return ["`CLOSED <closes> <shut> <rerouted>`, where closes is the number of `CLOSEFLOOR` events, shut the "
                "number of `SHUT_OUT` events and rerouted the number of `REROUTE` events."]

    def extra_commands(self, gen, p, focus):
        commands = []
        top = gen.spec.top()
        for _ in range(gen.rnd.randint(1, 2) if focus else (1 if gen.chance(0.3) else 0)):
            call = gen.rnd.choice(gen.calls)
            floor = gen.rnd.choice([call.dest, call.origin, gen.floor()]) if gen.chance(0.9) else 0
            close = max(0, call.tick + gen.rnd.randint(-3, 6))
            commands.append((close, f"CLOSEFLOOR at={close} floor={floor}"))
            reopen = close + gen.rnd.randint(2, 15)
            commands.append((reopen, f"OPENFLOOR at={reopen} floor={floor}"))
        if gen.chance(0.1 if focus else 0.03):  # an OPENFLOOR command for a floor that may be open
            tick = gen.rnd.randint(0, 20)
            commands.append((tick, f"OPENFLOOR at={tick} floor={gen.rnd.randint(1, top)}"))
        return commands
