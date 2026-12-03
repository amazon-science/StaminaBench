"""ETA (see engine/features/eta.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list

WAYS = ("SAME", "ANY")
COUNTS = ("STOPS", "RIDERS")


def counts_riders(spec) -> bool:
    """Whether a passenger can count as more than one rider (Groups, Wheelchair)."""
    return spec.has("groups") or spec.has("wheelchair")


def way_text(p) -> str:
    if p["way"] == "SAME":
        return ("The call is on the way of the car when d is e and f is the start floor or beyond the start floor in "
                "e.")
    return ("The call is on the way of the car when f is the start floor or beyond the start floor in e, whatever "
            "the direction d of the call.")


def counted(p, way: bool) -> str:
    """What K counts: on the way of the car (`way`), or before and at its turn floor."""
    if p["count"] == "STOPS":
        floors = "lie between x and f, x and f excluded" if way else "are beyond x in e, other than f"
        return (f"the number of the stops of the car that {floors}, where a floor is one stop however many riders "
                "have it as their destination and however many of the car's calls are of that floor")
    floors = "lies between x and f, x and f excluded" if way else "is beyond x in e and is not f"
    return f"the number of the riders of the car whose destination {floors}"


def riders_note(spec, p) -> str:
    if p["count"] == "STOPS":
        return ""
    once = ", whatever number of riders it counts as (see Cars)" if counts_riders(spec) else ""
    return f" In both cases each rider counts once{once}, also when several riders have the same destination."


class EtaDef(FeatureDef):
    NAME = "eta"
    TITLE = "ETA"
    POLICIES = ("ETA",)
    ADDED = ("Cars now have an estimated time of arrival at the floor of each hall call, and the new dispatch policy "
             "`ETA`, which sends each call to the car with the smallest one, is now the dispatch policy")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"way": rnd.choice(WAYS), "count": rnd.choice(COUNTS)}

    def param_changes(self, spec, p, rnd):
        way = ("A hall call ahead of a car now counts as on the way of the car in its ETA whatever the direction of "
               "the call" if p["way"] == "SAME" else
               "A hall call ahead of a car now counts as on the way of the car in its ETA only when the call has the "
               "direction of the car")
        count = ("The ETA of a car now counts its riders whose destination lies on its way, instead of its stops "
                 "there" if p["count"] == "STOPS" else
                 "The ETA of a car now counts its stops on its way, instead of its riders whose destination lies there")
        return [ParamChange("way", "ANY" if p["way"] == "SAME" else "SAME", way),
                ParamChange("count", "RIDERS" if p["count"] == "STOPS" else "STOPS", count)]

    def section(self, spec, p):
        from staminabench.benchmarks.elevator_sim.describe import floor_of_car  # describe imports the features
        t, d = spec.travel, spec.dwell
        head = (f"The ETA of a car for a hall call, its estimated time of arrival at the floor of the call, is a "
                f"number of ticks. For the hall call of floor f in direction d, the ETA of a car is S + T × L + D × K, "
                f"where T = {t} is the number of ticks that a car takes to travel from one floor to the next and "
                f"D = {d} the number of open ticks that a car gets when it opens, by the Building section. T and D are "
                "the same for every car, whatever other rules add to the travel or open ticks of some cars. Let x be "
                f"the floor of the car and e its direction. {floor_of_car()}")
        start = "\n".join([
            "The start floor of the car and S are:",
            "",
            "- for a `MOVING` car, the next floor in its direction, x + 1 when e is `UP` and x − 1 when e is `DOWN`, "
            "and S is the number of ticks left until it reaches that floor: when this is tick t and the car would "
            "reach the next floor in the motion step of tick t + k, S is k. These are the ticks that the car really "
            "still needs, by every rule that set the ticks of its travel to that floor;",
            "- for an `OPEN` car, x, and S is its open ticks at that moment;",
            "- for a car in any other state, x, and S is 0.",
        ])
        others = []
        if spec.has("doortime"):
            others.append("An `OPENING` or `CLOSING` car (see Doortime) is a car in another state: its start floor is "
                          "x and S is 0.")
        if spec.has("breakdowns"):
            others.append("A `BROKEN` car (see Breakdowns) is a car in another state, also when it broke down between "
                          "two floors or with its door open: its start floor is x and S is 0.")
        if others:
            start += "\n\n" + " ".join(others)
        cases = "\n".join([
            f"{way_text(p)} L, the number of floors that the car travels, and K, the number of the "
            f"{'stops' if p['count'] == 'STOPS' else 'riders'} that delay it on the way, are:",
            "",
            "1. when e is `NONE`: L is the distance between the start floor and f, and K is 0;",
            "2. otherwise, when the call is on the way of the car: L is the distance between the start floor and f, "
            f"and K is {counted(p, True)};",
            "3. otherwise: the car first goes on in its direction to its turn floor, and then comes back to f. Its "
            "turn floor is the floor farthest from x among the start floor, the stops of the car that are beyond x in "
            "e, and f when f is beyond x in e. L is the distance between the start floor and the turn floor plus the "
            f"distance between the turn floor and f, and K is {counted(p, False)}.",
        ]) + riders_note(spec, p)
        moment = ("The ETA of a car is computed with the state of the car at the moment when it is needed: its "
                  "state, floor, direction, open ticks, riders and stops at that moment, so that the calls assigned "
                  "to it earlier in the same assignment step count among its stops. When the call itself is one of "
                  "the calls of the car, this changes nothing in its ETA by the rules above.")
        return "\n\n".join([head, start, cases, moment])

    def policy_text(self, spec, p):
        from staminabench.benchmarks.elevator_sim.describe import ties_text
        return ("The dispatch policy is `ETA`: the call goes to the car with the smallest ETA for the call (see ETA), "
                "computed at the moment when the call is assigned, so that the calls assigned earlier in the same "
                f"step count among the stops of their cars. {ties_text(spec)}")

    def car_fields(self, spec, p):
        field = ("`<eta>` is the sum of the ETAs that the car had for the hall calls assigned to it, one for each of "
                 "its `ASSIGN` events, computed at the moment of the event, right after the call became its call "
                 "(see ETA), whatever the dispatch policy")
        sent = [text for name, text in (("parking", "parking (see Parking)"),
                                        ("uppeak", "sent to the lobby (see Up-peak)"),
                                        ("downpeak", "sent for down-peak (see Down-peak)"),
                                        ("homing", "homing (see Homing)"),
                                        ("spread", "spreading (see Spread)")) if spec.has(name)]
        if sent:
            field += (f". A car that was {and_list(sent, 'or')} is no longer so at that moment, as a hall call has been "
                      "assigned to it, so that the floor it was sent to is not one of its stops then, unless it is a "
                      "stop for another reason")
        return [field]
