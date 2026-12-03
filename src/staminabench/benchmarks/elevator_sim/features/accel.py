"""Accel (see engine/features/accel.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import ticks_text

MODES = ("START", "STOP", "BOTH")
SUMMARIES = {
    "START": "A car now takes more ticks to travel only to the first floor of a run, whether it is one of its stops "
             "or not",
    "STOP": "A car now takes more ticks to travel only to a floor that is one of its stops, whether it is the first "
            "floor of a run or not",
    "BOTH": "A car now takes more ticks to travel to the first floor of a run and to a floor that is one of its "
            "stops",
}


def slow_text(p) -> str:
    extra = ticks_text(p["extra"])
    stop = ("a floor that is one of the stops of the car (see Cars) at the moment when the ticks to travel to that "
            "floor are decided")
    if p["mode"] == "START":
        return (f"Accel adds {extra} to the travel to the first floor of a run, whether that floor is one of the "
                "stops of the car or not, and nothing to the travel to the other floors of the run.")
    if p["mode"] == "STOP":
        return (f"Accel adds {extra} to the travel to {stop}, whether it is the first floor of a run or not, and "
                "nothing to the travel to the other floors.")
    return (f"Accel adds {extra} to the travel to the first floor of a run, and {extra} to the travel to {stop}. It "
            f"adds {extra} only once to the travel to a floor that is both, and nothing to the travel to the other "
            "floors.")


class AccelDef(FeatureDef):
    NAME = "accel"
    TITLE = "Accel"
    ADDED = "Cars now accelerate and brake, so that the travel to some floors of a run takes more ticks"

    def sample_params(self, spec, rnd):
        return {"extra": rnd.choice((1, 2)), "mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        extra = 2 if p["extra"] == 1 else 1
        changes = [ParamChange("mode", m, SUMMARIES[m]) for m in MODES if m != p["mode"]]
        return changes + [ParamChange("extra", extra, f"Each floor to which Accel adds ticks now takes "
                                                      f"{ticks_text(extra)} more instead of {ticks_text(p['extra'])}")]

    def section(self, spec, p):
        inspection = (", and of the tick that a car in inspection mode takes more (see Inspection)"
                      if spec.has("inspection") else "")
        return ("A run of a car begins when the car departs, with its `DEPART` event, and ends when the car next "
                "stops and opens its door or halts. The first floor of a run is the floor that the car reaches first "
                "after it departs. The number of ticks that a car takes to travel to a floor is decided once: when "
                "the car departs, for the first floor of the run, and when it goes on past a floor in the motion "
                "step, for the next floor in its direction. It does not change after that, whatever happens before "
                f"the car reaches that floor.\n\n{slow_text(p)} The ticks that Accel adds come on top of the "
                f"{ticks_text(spec.travel)} that a car takes to travel to the next floor{inspection}.")

    def travel_rules(self, spec, p):
        return ["The travel to some floors of a run takes more ticks (see Accel)."]

    def car_fields(self, spec, p):
        return ["`<accel>` is the number of ticks that Accel added to the travel of the car over the whole run of the "
                "simulation, counted when they are decided"]
