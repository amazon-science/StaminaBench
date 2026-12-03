"""Rested (see engine/features/rested.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange

OTHERS = ("NEAREST", "LEAST")
RESETS = ("STATE", "ASSIGN")


class RestedDef(FeatureDef):
    NAME = "rested"
    TITLE = "Rested cars"
    POLICIES = ("RESTED",)
    ADDED = ("Cars now have an idle streak, and the new dispatch policy `RESTED`, which sends each hall call to the "
             "idle car that has been idle the longest, is now the dispatch policy")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"others": rnd.choice(OTHERS), "reset": rnd.choice(RESETS)}

    def param_changes(self, spec, p, rnd):
        others = ("When no car is idle, the dispatch policy `RESTED` now picks the car with the fewest calls, then "
                  "the nearest" if p["others"] == "NEAREST" else
                  "When no car is idle, the dispatch policy `RESTED` now picks the nearest car")
        reset = ("The idle streak of a car now also becomes 0 when a hall call is assigned to it"
                 if p["reset"] == "STATE" else
                 "The idle streak of a car no longer becomes 0 when a hall call is assigned to it")
        return [ParamChange("others", "LEAST" if p["others"] == "NEAREST" else "NEAREST", others),
                ParamChange("reset", "ASSIGN" if p["reset"] == "STATE" else "STATE", reset)]

    def section(self, spec, p):
        text = ["Every car has an idle streak, which is 0 at tick 0. In the tally step (see Ticks), every car counts "
                "its idle streak: the idle streak of a car that is `IDLE` at that moment grows by 1, and the idle streak "
                "of a car in any other state, such as `MOVING` or `OPEN`, becomes 0."]
        if p["reset"] == "ASSIGN":
            text.append("The idle streak of a car also becomes 0 at each of its `ASSIGN` events, right after the "
                        "event, whatever its state, so that a call assigned to it earlier in an assignment step makes "
                        "its idle streak 0 for the calls after it. The idle streak changes at no other moment.")
            since = (" and since its last `ASSIGN` event")
        else:
            text.append("The idle streak changes at no other moment: a hall call assigned to the car does not change "
                        "it.")
            since = ""
        text.append("So the idle streak of a car is the number of tally steps in a row, up to the last one"
                    f"{since}, at which the car was `IDLE`: a car that was in another state at the last tally step "
                    "has the idle streak 0, whatever its state now.")
        return " ".join(text)

    def policy_text(self, spec, p):
        # describe imports the features
        from staminabench.benchmarks.elevator_sim.describe import floor_of_car, ties_text
        if p["others"] == "NEAREST":
            others = "the call goes to the car whose floor is nearest to the floor of the call"
        else:
            others = ("the call goes to the car with the fewest calls, counting the calls assigned earlier in the "
                      "same step, and among cars with equally few calls, to the one whose floor is nearest to the "
                      "floor of the call")
        return ("The dispatch policy is `RESTED`: when at least one of the cars that the policy picks from is `IDLE`, "
                "the call goes to the idle car with the largest idle streak (see Rested cars), and among idle cars "
                "with equally large idle streaks, to the one whose floor is nearest to the floor of the call. When "
                f"none of the cars that the policy picks from is `IDLE`, {others}. {floor_of_car()} "
                f"{ties_text(spec)}")

    def step_notes(self, spec, p):
        return {"TALLY": ["Then every car counts its idle streak (see Rested cars)."]}

    def car_fields(self, spec, p):
        return ["`<streak>` is the largest idle streak that the car reached in a tally step, 0 when it never reached "
                "more (see Rested cars)"]
