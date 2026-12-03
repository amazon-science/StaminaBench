"""Passing (see engine/features/passing.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange

PASSES = ("ALL", "WAITING")
REVERSES = ("TRAVEL", "OPEN")


def reverse_summary(reverse: str) -> str:
    return {"TRAVEL": "the direction of its previous `DEPART` event",
            "OPEN": "the direction of its last `OPEN` event"}[reverse]


class PassingDef(FeatureDef):
    NAME = "passing"
    TITLE = "Passing"
    ADDED = ("Cars now write events when they go on past a floor and when they turn around, and the report counts "
             "the passes of each car")

    def sample_params(self, spec, rnd):
        return {"pass": rnd.choice(PASSES), "reverse": rnd.choice(REVERSES)}

    def param_changes(self, spec, p, rnd):
        passes = "WAITING" if p["pass"] == "ALL" else "ALL"
        reverse = "OPEN" if p["reverse"] == "TRAVEL" else "TRAVEL"
        return [
            ParamChange("pass", passes, "A car that goes on past a floor now writes `PASS` "
                        + ("only when a passenger waits there in its direction, instead of at every such floor"
                           if passes == "WAITING" else
                           "at every such floor, instead of only when a passenger waits there in its direction")),
            ParamChange("reverse", reverse, "A `DEPART` event is now followed by `REVERSE` when its direction is the "
                        f"opposite of {reverse_summary(reverse)}, instead of {reverse_summary(p['reverse'])}"),
        ]

    def section(self, spec, p):
        goes_on = ("When a moving car reaches a floor and goes on toward the next floor in its direction (see "
                   "Cars), the simulator writes `PASS <car> <floor>` right after it goes on")
        if p["pass"] == "ALL":
            passes = goes_on + "."
        else:
            passes = (goes_on + " when, at that moment, at least one passenger waits at that floor in the direction "
                      "of the car, whether the hall call of those passengers is assigned to that car, to another car "
                      "or to no car. When no passenger waits there in the direction of the car, the simulator writes "
                      "no `PASS`.")
        passes += " A car that stops and opens at the floor it reaches, or halts there, writes no `PASS` there."
        if spec.has("fire"):
            passes += (" A car under recall that turns back at the floor that it reaches (see Fire) goes on there "
                       "too, toward the next floor in its new direction, the direction toward the recall floor, which "
                       "is its direction for this rule.")
        if p["reverse"] == "TRAVEL":
            before = ("the direction of the previous `DEPART` event of the car, whatever happened since"
                      + (", such as going out of service (see Service)" if spec.has("service") else "")
                      + ". The first `DEPART` event of a car in the run writes no `REVERSE`.")
        else:
            before = ("the direction of the last `OPEN` event of the car before that departure, whenever it was. A "
                      "car that has not opened its door yet, or whose last `OPEN` event has the direction `NONE`, "
                      "writes no `REVERSE` when it departs.")
        reverse = ("When a car departs, the simulator writes `REVERSE <car> <floor> <direction>` right after its "
                   "`DEPART` event, with the floor and the direction of that event, when that direction is the "
                   f"opposite of {before}")
        return "\n\n".join([passes, reverse])

    def events(self, spec, p):
        return [Event("PASS", "car, floor", "The car went on past the floor (see Passing)."),
                Event("REVERSE", "car, floor, direction", "The car departed from the floor in the direction and "
                                                          "turned around (see Passing).")]

    def report_lines(self, spec, p):
        counts = " ".join(f"<n{f}>" for f in range(spec.floors))
        return [f"A line per car, in car order: `PASSED <car> {counts}`, where n0 to n{spec.top()} are the numbers "
                f"of the `PASS` events of the car at the floors 0 to {spec.top()}, one number per floor of the "
                "building, from floor 0 up."]
