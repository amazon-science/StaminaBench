"""Boardtime (see engine/features/boardtime.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.doortime import crowd_calls, restricted


def passengers(n: int) -> str:
    return "1 passenger" if n == 1 else f"{n} passengers"


class BoardtimeDef(FeatureDef):
    NAME = "boardtime"
    TITLE = "Boardtime"
    ADDED = "Boarding now takes time: only a few passengers board a car in one doors step"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"rate": rnd.choice((1, 2)), "mode": rnd.choice(("KEEP", "DOWN"))}

    def param_changes(self, spec, p, rnd):
        if p["mode"] == "KEEP":
            mode = ParamChange("mode", "DOWN", "The open ticks of a car whose boarding the rate cut in a doors step "
                                               "now go down in that step as usual")
        else:
            mode = ParamChange("mode", "KEEP", "The open ticks of a car whose boarding the rate cut in a doors step "
                                               "now stay as they are in that step")
        rate = 3 - p["rate"]
        verb = "boards" if rate == 1 else "board"
        return [mode, ParamChange("rate", rate, f"At most {passengers(rate)} now {verb} a car in one doors step, "
                                                f"instead of {passengers(p['rate'])}")]

    def section(self, spec, p):
        may = " and who may board it" if restricted(spec) else ""
        rate = passengers(p["rate"])
        verb = "boards" if p["rate"] == 1 else "board"
        head = (f"Boarding takes time: at most {rate} {verb} a car in one doors step. Once {rate} boarded a car in a "
                "doors step, the other passengers of the waiting line do not try to board it in that step, and they "
                f"stay in the waiting line. The rate cut the boarding of a car in a doors step when {rate} boarded "
                f"it in that step and, after the boarding, a passenger who waits at its floor in the direction of "
                f"the car{may} is still waiting there.")
        if p["mode"] == "KEEP":
            rule = ("In a doors step in which the rate cut the boarding of a car, its open ticks do not go down (see "
                    "Cars).")
        else:
            rule = ("The open ticks of a car go down by the rules of Cars also in a doors step in which the rate cut "
                    "its boarding.")
        return head + " " + rule

    def boarding_rules(self, spec, p):
        verb = "boards" if p["rate"] == 1 else "board"
        return [f"At most {passengers(p['rate'])} {verb} a car in one doors step (see Boardtime)."]

    def door_rules(self, spec, p):
        if p["mode"] == "KEEP":
            return ["Its open ticks do not go down in a doors step in which the rate of Boardtime cut its boarding "
                    "(see Boardtime)."]
        return []

    def car_fields(self, spec, p):
        return ["`<cuts>` is the number of doors steps in which the rate cut the boarding of the car"]

    def shape_calls(self, gen, p, focus):
        crowd_calls(gen, focus and gen.chance(0.6))
