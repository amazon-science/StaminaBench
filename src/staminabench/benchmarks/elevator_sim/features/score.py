"""Score, the dispatch policy SCORE (see engine/features/score.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange

MEASURES = ("FLOORS", "TURN")
WEIGHTS = (1, 2, 3)


def riders_text(spec) -> str:
    if spec.has("groups") or spec.has("wheelchair"):
        return "the riders count of the car (see Cars)"
    return "the number of its riders"


def distance_text(spec, p) -> str:
    from staminabench.benchmarks.elevator_sim.describe import floor_of_car
    plain = f"the distance between the floor of the car and the floor of the call. {floor_of_car()}"
    if p["measure"] == "FLOORS":
        return f"D is {plain} D does not depend on the state or the direction of the car."
    top = spec.top()
    return (f"D is {plain} A car that moves away from the floor of the call counts the trip to the end of the "
            "building in its direction and back instead. A car moves away from the floor of the call when it is "
            "`MOVING` with the direction `UP` and the floor of the call is its floor or below it, or `MOVING` with "
            "the direction `DOWN` and the floor of the call is its floor or above it. For such a car, D is "
            f"({top} − its floor) + ({top} − the floor of the call) when its direction is `UP`, and its floor + the "
            f"floor of the call when its direction is `DOWN`, where {top} is the top floor. A car in any other "
            "state, and a moving car that does not move away from the floor of the call, has the distance between "
            "floors as D.")


class ScoreDef(FeatureDef):
    NAME = "score"
    TITLE = "Score"
    POLICIES = ("SCORE",)
    ADDED = ("A new dispatch policy, `SCORE`, which gives a hall call to the car with the smallest score, is added and "
             "is now in force")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"wr": rnd.choice(WEIGHTS), "wc": rnd.choice(WEIGHTS), "measure": rnd.choice(MEASURES)}

    def param_changes(self, spec, p, rnd):
        wr = rnd.choice([w for w in WEIGHTS if w != p["wr"]])
        wc = rnd.choice([w for w in WEIGHTS if w != p["wc"]])
        measure = ("In the score of a car, a car that moves away from the floor of the call now counts the trip to "
                   "the end of the building and back as its distance" if p["measure"] == "FLOORS" else
                   "In the score of a car, the distance is now the distance between floors for every car, also for "
                   "a car that moves away from the floor of the call")
        return [ParamChange("wr", wr, f"In the score of a car, the weight of its riders is now {wr} instead of "
                                      f"{p['wr']}"),
                ParamChange("wc", wc, f"In the score of a car, the weight of its calls is now {wc} instead of "
                                      f"{p['wc']}"),
                ParamChange("measure", "TURN" if p["measure"] == "FLOORS" else "FLOORS", measure)]

    def section(self, spec, p):
        return (f"At every moment, a car has a score for each hall call: D + {p['wr']} × R + {p['wc']} × C. R is "
                f"{riders_text(spec)}, and C is the number of its calls at that moment. {distance_text(spec, p)}\n\n"
                "Every car has a scored sum, which is 0 at tick 0. Each time a hall call is assigned to a car, "
                "whatever rule of any section assigns it, the score of the car for that call is added to the scored "
                "sum of the car, at the moment of the `ASSIGN` event. This score is the one that the car has right "
                "before the call becomes its call: C counts its other calls, and not that call.")

    def policy_text(self, spec, p):
        from staminabench.benchmarks.elevator_sim.describe import ties_text
        return ("The dispatch policy is `SCORE`: the call goes to the car with the smallest score for the call (see "
                "Score). The scores are those that the cars have at the moment when the call is assigned, so that "
                f"the calls assigned earlier in the same step count in C. {ties_text(spec)}")

    def car_fields(self, spec, p):
        return ["`<scored>` is the scored sum of the car at the end (see Score)"]
