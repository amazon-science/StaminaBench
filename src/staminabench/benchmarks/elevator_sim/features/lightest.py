"""Lightest (see engine/features/lightest.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange

COUNTS = ("RIDERS", "PEOPLE")


def counts_riders(spec) -> bool:
    """Whether a passenger can count as more than one rider (Groups, Wheelchair)."""
    return spec.has("groups") or spec.has("wheelchair")


class LightestDef(FeatureDef):
    NAME = "lightest"
    TITLE = "Lightest car"
    POLICIES = ("LIGHT", "CALLS")
    ADDED = ("Cars now have a head count, and two new dispatch policies send each hall call to the car with the "
             "smallest head count (`LIGHT`) or the smallest head count plus calls (`CALLS`); `LIGHT` is now the "
             "dispatch policy")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"count": rnd.choice(COUNTS)}

    def param_changes(self, spec, p, rnd):
        if p["count"] == "RIDERS":
            return [ParamChange("count", "PEOPLE", "The head count of a car now also counts the passengers who wait "
                                                   "in its calls")]
        return [ParamChange("count", "RIDERS", "The head count of a car now counts only its riders, not the "
                                               "passengers who wait in its calls")]

    def section(self, spec, p):
        if counts_riders(spec):
            riders = ("its riders count (see Cars), the sum of the numbers of riders that its riders count as")
        else:
            riders = "its number of riders"
        text = [f"The head count of a car, whatever its state, is {riders}"]
        if p["count"] == "PEOPLE":
            each = (", each counted as the number of riders that it counts as (see Cars)" if counts_riders(spec)
                    else "")
            counting = " and count for hall calls (see Hall calls)" if spec.has("floorclose") else ""
            text[0] += (", plus the number of the passengers who wait in its calls: for each of its calls, the "
                        f"passengers who wait at the floor of the call in the direction of the call{counting}{each}.")
        else:
            text[0] += "; the passengers who wait in its calls do not count."
        if p["count"] == "PEOPLE":
            text.append("The head count of a car is taken at the moment when it is needed, with the riders and calls "
                        "that the car has and the passengers who wait at that moment, so that a call assigned to the "
                        "car earlier in the same assignment step counts with its passengers.")
        else:
            text.append("The head count of a car is taken at the moment when it is needed, with the riders that the "
                        "car has at that moment.")
        return " ".join(text)

    def policy_text(self, spec, p):
        # describe imports the features
        from staminabench.benchmarks.elevator_sim.describe import floor_of_car, ties_text
        if spec.policy == "LIGHT":
            rule = ("The dispatch policy is `LIGHT`: the call goes to the car with the smallest head count (see "
                    "Lightest car), and among cars with equally small head counts, to the one whose floor is nearest "
                    "to the floor of the call.")
        else:
            rule = ("The dispatch policy is `CALLS`: the call goes to the car with the smallest sum of its head count "
                    "(see Lightest car) and its number of calls, counting the calls assigned earlier in the same "
                    "step, and among cars with equally small sums, to the one whose floor is nearest to the floor of "
                    "the call.")
        return f"{rule} {floor_of_car()} {ties_text(spec)}"

    def car_fields(self, spec, p):
        return ["`<heads>` is the sum of the head counts of the car at its `ASSIGN` events, each taken right after "
                "the event, when the call that the event assigns is one of the calls of the car (see Lightest car), "
                "whatever the dispatch policy"]
