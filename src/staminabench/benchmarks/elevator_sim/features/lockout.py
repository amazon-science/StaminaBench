"""Lockout (see engine/features/lockout.py)."""

from staminabench.benchmarks.elevator_sim.features.base import LEFT_STATE, Event, FeatureDef, ParamChange

FLOORS = ("TOP", "TOP2")
CHECKS = ("BOTH", "TO", "FROM")


def secured_text(spec, p) -> str:
    if p["floors"] == "TOP":
        return f"the top floor, floor {spec.top()}"
    return f"the two top floors, floors {spec.top() - 1} and {spec.top()}"


def check_text(p) -> str:
    """The trips that a passenger without a badge may not make."""
    return {"BOTH": "to a secured floor or from a secured floor",
            "TO": "to a secured floor; it may travel from one",
            "FROM": "from a secured floor; it may travel to one"}[p["check"]]


def refused_text(p) -> str:
    return {"BOTH": "the floor where it waits or its destination is a secured floor",
            "TO": "its destination is a secured floor",
            "FROM": "the floor where it waits is a secured floor"}[p["check"]]


class LockoutDef(FeatureDef):
    NAME = "lockout"
    TITLE = "Lockout"
    ADDED = ("The top floors are now secured: a passenger without the new CALL key `badge` is refused some trips "
             "that touch them")

    def sample_params(self, spec, rnd):
        return {"floors": rnd.choice(FLOORS), "check": rnd.choice(CHECKS)}

    def param_changes(self, spec, p, rnd):
        floors = ParamChange("floors", "TOP2", "The two top floors are now secured, instead of the top floor only") \
            if p["floors"] == "TOP" else \
            ParamChange("floors", "TOP", "Only the top floor is now secured, instead of the two top floors")
        trips = {"BOTH": "the trips to or from a secured floor", "TO": "only the trips to a secured floor",
                 "FROM": "only the trips from a secured floor"}
        checks = [ParamChange("check", c, f"A passenger without a badge is now refused {trips[c]}, instead of "
                                          f"{trips[p['check']]}") for c in CHECKS if c != p["check"]]
        return [floors, rnd.choice(checks)]

    def section(self, spec, p):
        head = (f"The secured floors are {secured_text(spec, p)}. A passenger whose CALL command has the key `badge` "
                "has a badge; the other passengers have none. A passenger without a badge may not travel "
                f"{check_text(p)}.")
        reasons = ["when its CALL command creates it"]
        if spec.has("errands"):
            reasons.append("when it comes back from an errand (see Errands)")
        reasons.append("when it alights before its destination and waits at that floor")
        if spec.has("redirect"):
            reasons.append("when a GOTO command makes it wait again (see Redirect)")
        refuse = ("Each time a passenger without a badge begins to wait at a floor, for whatever reason (such as "
                  + ", ".join(reasons) + f"), it is refused when {refused_text(p)}: right after its `CALL` event, "
                  "the simulator writes `DENIED <passenger>`, and the passenger terminates in the state `LEFT`. It "
                  "leaves the waiting line, so that its hall call goes off when it was the last passenger of the call "
                  "(see Hall calls).")
        first = []
        if spec.has("balk"):
            first.append("balks (see Balk)")
        if spec.has("floorclose"):
            first.append("is shut out (see Closed floors)")
        if first:
            refuse += (f" A passenger who {' or '.join(first)} right after its `CALL` event is not refused: those "
                       "rules come first.")
        if spec.has("doortime") and spec.param("doortime", "reopen") == "ON":
            refuse += (" A passenger who is refused right after its `CALL` event does not make a `CLOSING` car "
                       "reopen (see Doortime): it is refused before that rule looks at it.")
        if p["check"] != "FROM":
            legs = []
            if spec.has("transfers"):
                legs.append("a passenger who is going to transfer has the sky lobby as its destination (see "
                            "Transfers), so that a secured onward floor makes it refused when it begins to wait "
                            "after its transfer, with that floor as its destination, and not when it begins to wait "
                            "before its transfer")
            if spec.has("couriers"):
                legs.append("a courier on its first leg has the destination of that leg (see Couriers), so that a "
                            "secured final destination makes it refused when it begins to wait for its last leg, and "
                            "not when it begins to wait for its first leg")
            if legs:
                refuse += (" The destination that is checked is the one that the passenger has right after its "
                           f"`CALL` event by the rules of the other sections: {'; and '.join(legs)}.")
        parts = [head, refuse]
        if spec.has("redirect") and p["check"] != "FROM":
            parts.append("A GOTO command whose floor `to` is a secured floor, for a passenger without a badge who has "
                         "been created and has not terminated, refuses that passenger, whatever its state, right "
                         "before the command takes effect: the simulator writes `DENIED <passenger>`, and the "
                         "passenger terminates in the state `LEFT`, leaving the waiting line or the car where it is. "
                         "The GOTO command then fails as for a passenger who has terminated: the simulator writes "
                         "`GOTO_FAILED <name>` (see Redirect).")
        return "\n\n".join(parts)

    def call_keys(self, spec, p):
        return [("badge=1", "The key `badge`, when present, is 1, and gives the passenger a badge (see Lockout).")]

    def events(self, spec, p):
        return [Event("DENIED", "passenger", "The passenger, who has no badge, was refused its trip.")]

    def states(self, spec, p):
        return [LEFT_STATE]

    def passenger_rules(self, spec, p):
        return ["A passenger without a badge may be refused right after its `CALL` event (see Lockout)."]

    def report_lines(self, spec, p):
        return ["`DENIALS <n>`, where n is the number of `DENIED` events."]

    def call_fields(self, gen, p, name, focus):
        if gen.chance(0.4 if focus else 0.2):
            return ["badge=1"]
        return []

    def shape_calls(self, gen, p, focus):
        if not focus:
            return
        top = gen.spec.top()
        for call in gen.calls:  # more trips that touch the secured floors
            if gen.chance(0.3):
                secured = gen.rnd.choice((top, top - 1))
                if gen.chance(0.5) and call.origin != secured:
                    call.dest = secured
                elif call.dest != secured:
                    call.origin = secured
