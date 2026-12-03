"""Idlefirst, the dispatch policy IDLEFIRST (see engine/features/idlefirst.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.parking import spread_calls

IDLES = ("IDLE", "FREE")
FALLBACKS = ("LEAST", "NEAREST")


class IdlefirstDef(FeatureDef):
    NAME = "idlefirst"
    TITLE = "Idle first"
    POLICIES = ("IDLEFIRST",)
    ADDED = ("A new dispatch policy, `IDLEFIRST`, which gives a hall call to an idle car when it can, is added and is "
             "now in force")

    def sample_params(self, spec, rnd):
        return {"idle": rnd.choice(IDLES), "fallback": rnd.choice(FALLBACKS)}

    def param_changes(self, spec, p, rnd):
        if spec.policy != "IDLEFIRST":
            return []
        idle = ("Under the policy `IDLEFIRST`, only an idle car with no stops now comes first" if p["idle"] == "IDLE"
                else "Under the policy `IDLEFIRST`, every idle car now comes first, whether it has stops or not")
        fallback = ("Under the policy `IDLEFIRST`, when no car comes first, the call now goes to the nearest car"
                    if p["fallback"] == "LEAST" else
                    "Under the policy `IDLEFIRST`, when no car comes first, the call now goes to the car with the "
                    "fewest calls")
        return [ParamChange("idle", "FREE" if p["idle"] == "IDLE" else "IDLE", idle),
                ParamChange("fallback", "NEAREST" if p["fallback"] == "LEAST" else "LEAST", fallback)]

    def section(self, spec, p):
        return ("Every car counts its idle calls, from 0 at tick 0. Each time a hall call is assigned to a car, "
                "whatever rule of any section assigns it, the car counts one more idle call when it is `IDLE` at the "
                "moment of the `ASSIGN` event. A car in any other state, such as `MOVING` or `OPEN`, does not count "
                "the call.")

    def policy_text(self, spec, p):
        from staminabench.benchmarks.elevator_sim.describe import floor_of_car, ties_text
        if p["idle"] == "IDLE":
            first = ("When at least one of the cars that the policy picks from is `IDLE`, the call goes to the one of "
                     "those `IDLE` cars whose floor is nearest to the floor of the call, whether it has stops or not.")
            moment = "Whether a car is `IDLE` is decided at the moment when the call is assigned."
        else:
            spread = ", whatever Spread calls a free car (see Spread)" if spec.has("spread") else ""
            first = (f"A car is free in this policy when it is `IDLE` and has no stops (see Cars){spread}. When at "
                     "least one of the cars that the policy picks from is free, the call goes to the one of those "
                     "free cars whose floor is nearest to the floor of the call.")
            moment = ("Whether a car is free is decided at the moment when the call is assigned, so that an `IDLE` "
                      "car that got a call earlier in the same step has a stop and is not free.")
        if p["fallback"] == "LEAST":
            other = ("Otherwise, the call goes to the car with the fewest calls, counting the calls assigned earlier "
                     "in the same step, and among cars with equally few calls, to the one whose floor is nearest to "
                     "the floor of the call.")
        else:
            other = "Otherwise, the call goes to the car whose floor is nearest to the floor of the call."
        return (f"The dispatch policy is `IDLEFIRST`. {first} {other} {moment} {floor_of_car()} {ties_text(spec)}")

    def car_fields(self, spec, p):
        return ["`<idlecalls>` is the number of idle calls that the car counted (see Idle first)"]

    def shape_calls(self, gen, p, focus):
        if focus:
            spread_calls(gen, 2, 8, 0.3)
