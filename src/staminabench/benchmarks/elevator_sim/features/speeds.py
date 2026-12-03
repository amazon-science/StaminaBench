"""Speeds (see engine/features/speeds.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.groups import EACH_ONCE, counting_titles

MODES = ("LOADED", "CAR", "UP")
CARS = ("A", "LAST")


def car_text(spec, p) -> str:
    if p["car"] == "A":
        return "car A"
    return f"the last car of the group in car order, car {spec.car_names()[-1]}"


def slow_text(spec, p) -> str:
    if p["mode"] == "LOADED":
        if counting_titles(spec):  # the engine counts the passengers who ride in the car
            return (f"A car in which at least {p['heavy']} passengers ride at the moment when the ticks to travel to "
                    f"a floor are decided, {EACH_ONCE}, takes 1 more tick to travel to that floor.")
        return (f"A car that has at least {p['heavy']} riders at the moment when the ticks to travel to a floor are "
                "decided takes 1 more tick to travel to that floor.")
    if p["mode"] == "CAR":
        return f"The slow car, {car_text(spec, p)}, takes 1 more tick to travel to every floor."
    return "A car whose direction is `UP` takes 1 more tick to travel to every floor; a car going `DOWN` does not."


SUMMARIES = {
    "LOADED": "A car now travels more slowly when it has many riders",
    "CAR": "One car now travels more slowly than the others, whatever its riders and its direction",
    "UP": "A car now travels more slowly when it goes up, whatever its riders",
}


class SpeedsDef(FeatureDef):
    NAME = "speeds"
    TITLE = "Speeds"
    ADDED = "Some cars now travel more slowly than others"

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES), "heavy": rnd.choice((2, 3)), "car": rnd.choice(CARS)}

    def param_changes(self, spec, p, rnd):
        changes = [ParamChange("mode", m, SUMMARIES[m]) for m in MODES if m != p["mode"]]
        if p["mode"] == "LOADED":
            heavy = 5 - p["heavy"]
            changes.append(ParamChange("heavy", heavy, f"A car now travels more slowly when it has at least {heavy} "
                                                       f"riders instead of {p['heavy']}"))
        if p["mode"] == "CAR":
            car = "LAST" if p["car"] == "A" else "A"
            new = "the last car of the group" if car == "LAST" else "car A"
            old = "the last car of the group" if car == "A" else "car A"
            changes.append(ParamChange("car", car, f"The slow car is now {new} instead of {old}"))
        return changes

    def section(self, spec, p):
        text = [slow_text(spec, p), "The ticks that a car takes to travel to a floor are decided once: when the car "
                "departs, for the first floor after its departure, and when it goes on past a floor in the motion "
                "step, for the next floor in its direction. They do not change after that, whatever happens before "
                "the car reaches that floor."]
        if p["mode"] == "LOADED" and spec.has("weights"):
            text.append("Only the number of riders counts, not their weights.")
        if spec.has("accel"):
            text.append("The tick that Speeds adds comes on top of the ticks that Accel adds, also for the floors "
                        "to which Accel adds ticks.")
        if spec.has("inspection"):
            text.append("The tick that Speeds adds also comes on top of the tick that a car in inspection mode "
                        "takes more (see Inspection).")
        return " ".join(text)

    def travel_rules(self, spec, p):
        return ["Some cars take 1 more tick to travel to a floor (see Speeds)."]

    def car_fields(self, spec, p):
        return ["`<slow>` is the number of floors to whose travel Speeds added 1 tick, counted when the ticks are "
                "decided"]

    def shape_calls(self, gen, p, focus):
        if focus and p["mode"] == "LOADED":  # crowds at the lobby, so that cars carry many riders
            for call in gen.calls:
                if gen.chance(0.5):
                    call.origin, call.dest = 0, gen.other_floor(0)
