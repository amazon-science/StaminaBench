"""Express (see engine/features/express.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list, stop_exceptions

CARS = ("A", "LAST")
SERVES = ("HIGH", "ODD", "EVEN")


def express_letter(spec, p) -> str:
    return "A" if p["car"] == "A" else spec.car_names()[-1]


def served(spec, p) -> list:
    if p["serves"] == "HIGH":
        return [0] + list(range(p["low"], spec.floors))
    return [0] + [f for f in range(1, spec.floors) if f % 2 == (1 if p["serves"] == "ODD" else 0)]


def floors_text(floors) -> str:
    return ("floor " if len(floors) == 1 else "floors ") + and_list([str(f) for f in floors])


def serves_summary(p, kind) -> str:
    if kind == "HIGH":
        return f"the lobby and the floors from {p['low']} up"
    return f"the lobby and the {kind.lower()} floors"


class ExpressDef(FeatureDef):
    NAME = "express"
    TITLE = "Express"
    ADDED = "One car is now an express car, which serves only the lobby and some of the floors"
    RESTRICTS_CARS = True
    RESTRICTS_BOARDING = True

    def sample_params(self, spec, rnd):
        return {"car": rnd.choice(CARS), "serves": rnd.choice(SERVES), "low": rnd.randint(2, spec.top() - 2)}

    def param_changes(self, spec, p, rnd):
        car = "LAST" if p["car"] == "A" else "A"
        summary = ("The express car is now the last car of the group instead of car A" if car == "LAST" else
                   "The express car is now car A instead of the last car of the group")
        changes = [ParamChange("car", car, summary)]
        for kind in SERVES:
            if kind != p["serves"]:
                changes.append(ParamChange("serves", kind, f"The express car now serves {serves_summary(p, kind)}, "
                                                           f"instead of {serves_summary(p, p['serves'])}"))
        if p["serves"] == "HIGH":
            low = rnd.choice([v for v in range(2, spec.top() - 1) if v != p["low"]])
            changes.append(ParamChange("low", low, f"The express car now serves the lobby and the floors from {low} "
                                                   f"up, instead of from {p['low']} up"))
        return changes

    def section(self, spec, p):
        letter = express_letter(spec, p)
        which = (f"Car {letter} is the express car." if p["car"] == "A" else
                 f"The express car is the last car of the group in car order, car {letter}.")
        yes = served(spec, p)
        no = [f for f in range(spec.floors) if f not in yes]
        passing = ("When the express car, moving, reaches a floor that it does not serve, it never stops there, "
                   "whatever the reasons to stop (see Cars): it goes on when it has work beyond the floor in its "
                   "direction, and halts there otherwise.")
        if spec.has("inspection"):
            passing += " This holds also when the express car is in inspection mode (see Inspection)."
        passing += "".join(f" But {exception}, also when the express car does not serve that floor."
                           for exception in stop_exceptions(spec))
        if spec.has("service") and spec.param("service", "mode") == "NOW":
            passing += (" This holds also when the express car is going out of service while it moves (see "
                        "Service): it stops and opens at the next floor that it reaches and serves, and when it "
                        "halts at a floor that it does not serve before that, it goes out of service in the "
                        "departure step of that tick when it has no riders, instead of the choice of that step.")
        text = [
            f"{which} It serves {serves_summary(p, p['serves'])}: {floors_text(yes)}. It does not serve "
            f"{floors_text(no)}. The other cars serve every floor.",
            "In the assignment step, the express car can take a hall call only when it serves the floor of the call "
            "and at least one passenger of the call has a destination that the express car serves.",
            "No passenger may board the express car at a floor that it does not serve, and no passenger whose "
            "destination is a floor that it does not serve may board it. Such a passenger is not in the line of the "
            "passengers who try to board the express car: it stays in the waiting line, and the passengers after it "
            "try to board as usual. This holds for every rule that speaks of a passenger who may board a car.",
            passing,
        ]
        nearest = spec.has("floorclose") and spec.param("floorclose", "riders") == "NEAREST"
        givers = [g for g, on in (("a GOTO command (see Redirect)", spec.has("redirect")),
                                  ("a reroute (see Closed floors)", nearest)) if on]
        if givers:
            give = " or ".join(givers)
            text.append(f"{give[0].upper()}{give[1:]} can give a rider of the express car a destination that the "
                        "express car does not serve. While the car moves, it never stops at that floor, by the rule "
                        "above: it goes on past the floor while it has work beyond it in its direction, and halts "
                        "there otherwise. The rule of the departure step on an idle car one of whose riders has its "
                        "floor as its destination (see Ticks) applies to the express car also at a floor that it does "
                        "not serve: when the car opens its door there by that rule, that rider alights there, and no "
                        "passenger boards it there.")
        if spec.keep:
            text.append("When the express car closes its door at a floor, each of its calls of that floor that is "
                        "still on and of which no passenger has a destination that the express car serves "
                        "loses its car as the car closes.")
        return "\n\n".join(text)

    def order_rules(self, spec, p):
        return ["The express car can take only some of the hall calls (see Express)."]

    def call_rules(self, spec, p):
        if spec.keep:
            return ["A call of the express car can also lose its car when the express car closes its door at the "
                    "floor of the call (see Express)."]
        return []

    def stop_rules(self, spec, p):
        but = ", but for the exceptions that Express names" if stop_exceptions(spec) else ""
        return [f"The express car, moving, never stops at a floor that it does not serve{but} (see Express)."]

    def boarding_rules(self, spec, p):
        return ["Some passengers may not board the express car (see Express)."]

    def shape_calls(self, gen, p, focus):
        if not focus:
            return
        yes = served(gen.spec, p)
        for call in gen.calls:  # more trips between the floors that the express car serves
            if gen.chance(0.5):
                call.origin = gen.rnd.choice(yes)
                call.dest = gen.rnd.choice([f for f in yes if f != call.origin])
