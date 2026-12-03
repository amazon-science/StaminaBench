"""Collective (see engine/features/collective.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange

FIRSTS = ("COMING", "IDLE")
OPENS = ("COMING", "OTHER")


class CollectiveDef(FeatureDef):
    NAME = "collective"
    TITLE = "Collective"
    POLICIES = ("COLLECTIVE",)
    ADDED = ("The new dispatch policy `COLLECTIVE`, which prefers the cars coming toward a hall call in its direction, "
             "is now the dispatch policy")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"first": rnd.choice(FIRSTS), "open": rnd.choice(OPENS)}

    def param_changes(self, spec, p, rnd):
        first = ("The dispatch policy `COLLECTIVE` now prefers the idle cars to the cars coming toward a call"
                 if p["first"] == "COMING" else
                 "The dispatch policy `COLLECTIVE` now prefers the cars coming toward a call to the idle cars")
        opened = ("An open car now also counts as coming toward a hall call ahead of it in its direction"
                  if p["open"] == "OTHER" else "Only a moving car now counts as coming toward a hall call")
        return [ParamChange("first", "IDLE" if p["first"] == "COMING" else "COMING", first),
                ParamChange("open", "COMING" if p["open"] == "OTHER" else "OTHER", opened)]

    def section(self, spec, p):
        from staminabench.benchmarks.elevator_sim.describe import floor_of_car  # describe imports the features
        states = "`MOVING` or `OPEN`" if p["open"] == "COMING" else "`MOVING`"
        text = [f"A car is coming toward the hall call of floor f in direction d when it is {states}, its direction "
                "is d, and f is beyond its floor in d: a car going `UP` toward an `UP` call above its floor, or going "
                f"`DOWN` toward a `DOWN` call below its floor. {floor_of_car()} A car whose floor is f is not coming "
                "toward the call, and neither is a car whose direction is the opposite of d or `NONE`."]
        named = []
        if spec.has("doortime"):
            named.append("an `OPENING` or `CLOSING` car (see Doortime)")
        if spec.has("breakdowns"):
            named.append("a `BROKEN` car (see Breakdowns), also one that broke down while it was moving")
        such = f", such as {' or '.join(named)}," if named else ""
        if p["open"] == "COMING":
            text.append("An `OPEN` car is coming toward the call by its floor and the direction that it has at that "
                        f"moment, whoever boards it. A car in any other state{such} is never coming toward a call.")
        else:
            text.append("Only a `MOVING` car can be coming toward a call: an `OPEN` car is not, whatever its "
                        f"direction, and neither is a car in any other state{such.rstrip(',')}.")
        text.append("Whether a car is coming toward a call is decided with its state, floor and direction at the "
                    "moment when it is needed.")
        return " ".join(text)

    def policy_text(self, spec, p):
        from staminabench.benchmarks.elevator_sim.describe import floor_of_car, ties_text
        coming = "the cars that are coming toward the call (see Collective)"
        groups = [coming, "the `IDLE` cars"] if p["first"] == "COMING" else ["the `IDLE` cars", coming]
        return ("The dispatch policy is `COLLECTIVE`: it ranks the cars in three groups, and the call goes to a car of "
                "the first group that holds one of the cars that the policy picks from. The groups are, in this "
                f"order: {groups[0]}; {groups[1]}; every other car. Within that group, the call goes to the car whose "
                f"floor is nearest to the floor of the call. {floor_of_car()} {ties_text(spec)}")

    def car_fields(self, spec, p):
        return ["`<coming>` is the number of the `ASSIGN` events of the car at which it was coming toward the call "
                "that the event assigned to it (see Collective), whatever the dispatch policy"]
