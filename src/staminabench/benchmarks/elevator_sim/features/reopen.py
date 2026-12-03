"""Reopen (see engine/features/reopen.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.doortime import crowd_calls

MAXES = (4, 5, 6)


class ReopenDef(FeatureDef):
    NAME = "reopen"
    TITLE = "Reopen"
    ADDED = "The open ticks of a car now grow again when passengers board it"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(("RESET", "ADD")), "max": rnd.choice(MAXES)}

    def param_changes(self, spec, p, rnd):
        if p["mode"] == "RESET":
            return [ParamChange("mode", "ADD", "When passengers board a car, its open ticks now grow by 1 per "
                                               f"passenger within an allowance of {p['max']} ticks per opening, "
                                               "instead of going back to the open ticks it got when it opened")]
        new = rnd.choice([v for v in MAXES if v != p["max"]])
        return [ParamChange("mode", "RESET", "When passengers board a car, its open ticks now go back to the open "
                                             "ticks it got when it opened, instead of growing by 1 per passenger"),
                ParamChange("max", new, f"The allowance of open ticks per opening of a car is now {new} instead of "
                                        f"{p['max']}")]

    def section(self, spec, p):
        head = ("When passengers board an open car, its open ticks grow again. This happens in each doors step in "
                "which at least one passenger boarded the car, right after the rules of Cars on its open ticks in "
                "that step, by which they went down by 1 or stayed as they were, and before the car closes its door "
                "when they are 0.")
        if p["mode"] == "RESET":
            rule = ("When the open ticks of the car are then fewer than the open ticks that it got at its last "
                    "`OPEN` event, they become that number.")
        else:
            rule = ("They then grow by 1 for each passenger who boarded the car in that doors step, within an "
                    f"allowance of {p['max']} ticks per opening: the open ticks that the car got at its last `OPEN` "
                    "event plus all the ticks that this rule added to it since that event are at most "
                    f"{p['max']}. So when k passengers boarded it, they grow by k, or by what is left of the "
                    "allowance when that is less than k, and they do not grow when nothing is left.")
        extra = []
        if spec.has("holddoor"):
            extra.append("The open ticks that a car got at an `OPEN` event include the ticks of the holds that "
                         "waited for that event, and a HOLD command for an open car does not change that number "
                         "(see Holddoor).")
        if spec.has("walkin") and spec.param("walkin", "press") == "ON":
            if spec.param("walkin", "mode") == "FIRST":
                extra.append("The open ticks that a car got at an `OPEN` event are those that it has once the riders "
                             "who alight at that event have alighted: they include the tick that each `WALKIN` event "
                             "of that moment adds, when a rider who alights there begins to wait there at once (see "
                             "Walk-in). The ticks of the `WALKIN` events written after that moment do not count in "
                             "that number, nor in the ticks that this rule added.")
            else:
                extra.append("The ticks that `WALKIN` events add to the open ticks of a car (see Walk-in) do not "
                             "count in the open ticks that the car got at its `OPEN` event, nor in the ticks that "
                             "this rule added.")
        if spec.has("doortime"):
            extra.append("A car that reopens (see Doortime) writes no `OPEN` event, so its last `OPEN` event, "
                         "and what this rule counts from it, stay the same.")
        return " ".join([head, rule] + extra)

    def door_rules(self, spec, p):
        return ["In a doors step in which passengers boarded the car, its open ticks can then grow again (see "
                "Reopen)."]

    def car_fields(self, spec, p):
        return ["`<added>` is the total number of ticks by which the rule of Reopen made the open ticks of the car "
                "grow"]

    def shape_calls(self, gen, p, focus):
        crowd_calls(gen, focus and gen.chance(0.5))
