"""Fussy (see engine/features/fussy.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.crowding import counted
from staminabench.benchmarks.elevator_sim.features.doortime import crowd_calls

CALLS = ("DROP", "KEEP")
CROWDS = (1, 2, 3)


def riders(n: int) -> str:
    return "1 rider" if n == 1 else f"{n} riders"


def fewer(spec, values):
    """The values below the capacity, so that fussy passengers refuse some cars that have room; all of them when none
    is below it."""
    return [v for v in values if v < spec.capacity] or list(values)


def too_full(spec, p) -> str:
    if counted(spec):
        return f"its riders count (see Cars) is {p['crowd']} or more"
    return f"it has {riders(p['crowd'])} or more"


class FussyDef(FeatureDef):
    NAME = "fussy"
    TITLE = "Fussy passengers"
    ADDED = "Fussy passengers now refuse to board a car that is too full for them"
    RESTRICTS_CARS = True
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"crowd": rnd.choice(fewer(spec, CROWDS)), "call": rnd.choice(CALLS)}

    def param_changes(self, spec, p, rnd):
        if p["call"] == "DROP":
            call = ParamChange("call", "KEEP", "When a fussy passenger refuses the car of its hall call, the call now "
                                               "keeps that car until the car closes its door")
        else:
            call = ParamChange("call", "DROP", "When a fussy passenger refuses the car of its hall call, the call now "
                                               "loses that car at once")
        crowd = rnd.choice(fewer(spec, [c for c in CROWDS if c != p["crowd"]]))
        return [call, ParamChange("crowd", crowd, f"A car is now too full for fussy passengers when it has "
                                                  f"{riders(crowd)} or more, instead of {p['crowd']}")]

    def section(self, spec, p):
        head = ("A passenger whose CALL command has the key `fussy=1` is fussy; the other passengers are not. A "
                "passenger stays fussy, or not, for the whole run. A car "
                f"is too full for fussy passengers when {too_full(spec, p)}.")
        refuse = ("In a doors step, a fussy passenger who tries to board a car and would board it by every other rule "
                  "of the boarding (see Cars) refuses the car when the car is too full for fussy passengers at that "
                  "moment, counting the passengers who boarded it earlier in the same doors step: the simulator "
                  "writes `REFUSE <passenger> <car>`, the passenger does not board and stays in the waiting line, "
                  "and the passengers who would try after it still try to board, each by the same rules. A "
                  "passenger who would not board by the other rules does not refuse and writes no `REFUSE` event. "
                  "A fussy passenger who refuses a car tries again, by the same rules, in each later doors step in "
                  "which it may try to board that car or another one.")
        others = []
        if spec.has("groups") and spec.param("groups", "mode") == "BLOCK":
            others.append("A passenger who refuses a car has room in it, so its refusal does not end the boarding "
                          "of that car (see Groups).")
        if spec.has("weights") and spec.param("weights", "mode") == "STOP":
            others.append("A passenger who refuses a car fits by its weight, so its refusal does not end the "
                          "boarding of that car (see Weights).")
        if spec.has("boardtime"):
            others.append("A passenger who refuses a car has not boarded it, so it does not count toward the rate "
                          "of Boardtime.")
        if others:
            refuse += " " + " ".join(others)
        if p["call"] == "DROP":
            call = ("The hall call of the passenger, the call of its floor in its direction, stays on while the "
                    "passenger waits. Right after a `REFUSE` event, when that call is assigned to the car that the "
                    "passenger refused, it loses its car.")
        else:
            close = ("as the Hall calls section says for every call that is still on when its car closes its door "
                     "at its floor" if not spec.keep else
                     "although the Cars section lets a call that is still on keep its car when that car closes its "
                     "door")
            call = ("The hall call of the passenger, the call of its floor in its direction, stays on while the "
                    "passenger waits. When that call is assigned to the car that the passenger refused, it keeps that "
                    "car for now. When that car then closes its door, each call of its floor that is still on and "
                    "assigned to it, and that was assigned to it at a `REFUSE` event of one of the passengers of the "
                    "call for that car since the car's last `OPEN` event, loses its car right after the `CLOSE` "
                    f"event, {close}. This holds also when the call went off and came on again since that `REFUSE` "
                    "event, and when the passenger who refused no longer waits in it.")
        counting = " and count for hall calls (see Hall calls)" if spec.has("floorclose") else ""
        fussy_call = ("A fussy call is a hall call that is on and whose passengers, the passengers who wait at its "
                      f"floor in its direction{counting}, are all fussy. A car "
                      "that is too full for fussy passengers cannot take a fussy call in the assignment step (see "
                      "Dispatch policy).")
        return "\n\n".join([head, refuse, call + " " + fussy_call])

    def call_keys(self, spec, p):
        return [("fussy=1", "The key `fussy`, when present, is 1 (see Fussy passengers).")]

    def events(self, spec, p):
        return [Event("REFUSE", "passenger, car", "The fussy passenger refused to board the car, which was too full "
                                                  "for it.")]

    def order_rules(self, spec, p):
        return ["A car that is too full for fussy passengers cannot take a fussy call (see Fussy passengers)."]

    def boarding_rules(self, spec, p):
        return ["A fussy passenger refuses a car that is too full for it (see Fussy passengers)."]

    def passenger_fields(self, spec, p):
        return ["`<refusals>` is the number of its `REFUSE` events"]

    def call_fields(self, gen, p, name, focus):
        if gen.chance(0.5 if focus else 0.15):
            return ["fussy=1"]
        return []

    def shape_calls(self, gen, p, focus):
        crowd_calls(gen, focus)  # passengers who travel together fill a car before a fussy passenger tries
