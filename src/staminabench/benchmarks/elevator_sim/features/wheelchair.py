"""Wheelchair (see engine/features/wheelchair.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.doortime import reopens
from staminabench.benchmarks.elevator_sim.features.groups import riders_count_rules, riders_count_stop_rules

MODES = ("SHARE", "ALONE")


class WheelchairDef(FeatureDef):
    NAME = "wheelchair"
    TITLE = "Wheelchair"
    ADDED = "Passengers in wheelchairs now take the room of more riders in a car and keep its door open longer"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES), "extra": rnd.choice((1, 2))}

    def param_changes(self, spec, p, rnd):
        if p["mode"] == "SHARE":
            mode = ParamChange("mode", "ALONE", "A wheelchair passenger now takes the room of a whole car, so that it "
                                                "rides alone")
        else:
            mode = ParamChange("mode", "SHARE", "A wheelchair passenger now counts as 2 riders and can share a car "
                                                "with other passengers")
        extra = 3 - p["extra"]
        return [mode, ParamChange("extra", extra, f"The open ticks that wheelchair passengers add to a car are now "
                                                  f"{extra} instead of {p['extra']}")]

    def section(self, spec, p):
        c = spec.capacity
        if p["mode"] == "SHARE":
            count = "A wheelchair passenger counts as 2 riders in the riders count of a car (see Cars)."
            if spec.has("groups"):
                count += (" A wheelchair passenger who is a group of k (see Groups) counts as k + 1 riders, 2 for "
                          f"the passenger with its wheelchair and 1 for each companion, or as {c} riders when k + 1 "
                          f"is more than {c}.")
        else:
            group = ", whether it is a group or not (see Groups)" if spec.has("groups") else ""
            count = (f"A wheelchair passenger counts as {c} riders in the riders count of a car (see Cars){group}. So "
                     "it has room only in a car with no riders, and while it rides a car, no other passenger has room "
                     "in that car.")
        return "\n\n".join([
            "A passenger whose CALL command has the key `chair=1` is a wheelchair passenger. " + count,
            "Wheelchair passengers change no rule on which car takes a hall call or on where a car stops: a car "
            "stops and opens for its calls and for its other reasons to stop even when the wheelchair passengers who "
            "wait there have no room. A wheelchair passenger who has no room stays in the waiting line, and the car "
            "closes its door when its open ticks reach 0, as for any passenger who does not board (see Cars).",
        ])

    def call_keys(self, spec, p):
        return [("chair=1", "The key `chair`, when present, is 1 (see Wheelchair).")]

    def boarding_rules(self, spec, p):
        return [] if spec.has("groups") else riders_count_rules(spec)

    def stop_rules(self, spec, p):
        return [] if spec.has("groups") else riders_count_stop_rules(spec)

    def door_rules(self, spec, p):
        more = "1 more open tick" if p["extra"] == 1 else f"{p['extra']} more open ticks"
        return [f"When a car opens and one of its riders at that moment, before any rider alights, is a wheelchair "
                f"passenger (see Wheelchair), it gets {more}"
                + ("; a car that reopens (see Doortime) does not open in this way and gets no such ticks"
                   if reopens(spec) else "")
                + f". When a wheelchair passenger boards a car, the open ticks "
                f"of the car grow by {p['extra']} right after its `BOARD` event, before they go down in that doors "
                "step."]

    def car_fields(self, spec, p):
        return ["`<held>` is the number of open ticks that the two rules on wheelchair passengers in Cars added to the "
                "car in the whole run"]

    def call_fields(self, gen, p, name, focus):
        if gen.chance(0.4 if focus else 0.12):
            return ["chair=1"]
        return []
