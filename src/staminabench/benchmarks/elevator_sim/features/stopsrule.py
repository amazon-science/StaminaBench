"""Stopsrule, the dispatch policy STOPS (see engine/features/stopsrule.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange

COUNTS = ("ALL", "OTHER", "WITH")


def count_text(count: str) -> str:
    """What the number of stops that the policy compares counts, for the summary of a change."""
    if count == "ALL":
        return "all its stops, also a stop at its own floor"
    if count == "OTHER":
        return "its stops other than its own floor"
    return "its stops together with the floor of the call"


def rule_text(count: str) -> str:
    if count == "ALL":
        return ("The number of stops of a car is counted as the section Fewest stops says, and a stop at the floor of "
                "the car counts like any other.")
    if count == "OTHER":
        return ("The number of stops of a car is counted as the section Fewest stops says, but without the floor of "
                "the car: when the floor of the car is one of its stops, it does not count.")
    return ("The number of stops of a car is counted as the section Fewest stops says, but with the floor of the call "
            "added to its stops: it is the number of its stops, plus 1 when the floor of the call is not one of its "
            "stops.")


class StopsruleDef(FeatureDef):
    NAME = "stopsrule"
    TITLE = "Fewest stops"
    POLICIES = ("STOPS",)
    ADDED = ("A new dispatch policy, `STOPS`, which gives a hall call to the car with the fewest stops, is added and "
             "is now in force")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"count": rnd.choice(COUNTS)}

    def param_changes(self, spec, p, rnd):
        if spec.policy != "STOPS":
            return []
        return [ParamChange("count", count, f"Under the policy `STOPS`, the number of stops of a car now counts "
                                            f"{count_text(count)}, instead of {count_text(p['count'])}")
                for count in COUNTS if count != p["count"]]

    def section(self, spec, p):
        return ("The number of stops of a car is the number of different floors that are its stops (see Cars), at "
                "the moment when it is counted. A floor that is a stop of the car for several reasons, such as the "
                "destination of two of its riders, or the destination of a rider and the floor of one of its calls, "
                "counts once. A stop at the floor of the car counts too, whatever the state of the car.\n\n"
                "Every car has a stop sum, which is 0 at tick 0. In the tally step, after the rules of that step "
                "that come before this one (see Ticks), every car, in any state, adds its number of stops at that "
                "moment to its stop sum.")

    def policy_text(self, spec, p):
        from staminabench.benchmarks.elevator_sim.describe import floor_of_car, ties_text
        return ("The dispatch policy is `STOPS`: the call goes to the car with the fewest stops, and among cars with "
                "equally few stops, to the one whose floor is nearest to the floor of the call. "
                f"{rule_text(p['count'])} The stops are those that the car has at the moment when the call is "
                "assigned, so that the calls assigned earlier in the same step count, and the call that is being "
                "assigned is not one of its calls yet. "
                + ("A car that is parking or is sent somewhere by another section still has that floor among its "
                   "stops at that moment, since it stops being sent only once the call is assigned to it. "
                   if any(spec.has(n) for n in ("parking", "uppeak", "downpeak", "homing", "spread")) else "")
                + f"{floor_of_car()} {ties_text(spec)}")

    def step_notes(self, spec, p):
        return {"TALLY": ["Then every car adds its number of stops to its stop sum (see Fewest stops)."]}

    def car_fields(self, spec, p):
        return ["`<stopsum>` is the stop sum of the car at the end (see Fewest stops)"]
