"""Nudging (see engine/features/nudging.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.doortime import crowd_calls, restricted
from staminabench.benchmarks.elevator_sim.features.groups import counting_titles

LIMITS = (3, 4, 5)


class NudgingDef(FeatureDef):
    NAME = "nudging"
    TITLE = "Nudging"
    ADDED = ("Passengers left behind by a full car now obstruct its door, and a car whose door has been open too "
             "long nudges: it closes its door whatever keeps it open")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice(LIMITS), "count": rnd.choice(("TOTAL", "QUIET"))}

    def param_changes(self, spec, p, rnd):
        if p["count"] == "TOTAL":
            count = ParamChange("count", "QUIET", "The nudge count of a car now counts only the doors steps in a row "
                                                  "in which no passenger boarded it, instead of every doors step in "
                                                  "which it is open")
        else:
            count = ParamChange("count", "TOTAL", "The nudge count of a car now counts every doors step in which it "
                                                  "is open, instead of only the doors steps in a row in which no "
                                                  "passenger boarded it")
        limit = rnd.choice([v for v in LIMITS if v != p["limit"]])
        return [count, ParamChange("limit", limit, f"A car now nudges when its nudge count is {limit} or more, "
                                                   f"instead of {p['limit']} or more")]

    def section(self, spec, p):
        may = " and who may board it" if restricted(spec) else ""
        full = (f"its riders count (see Cars) is {spec.capacity}" if counting_titles(spec) else
                f"it has {spec.capacity} riders")
        obstructed = (f"A car is obstructed in a doors step when, after the boarding of that step, {full} and a "
                      f"passenger who waits at its floor in the direction of the car{may} is still waiting there. In "
                      "a doors step in which a car is obstructed, its open ticks do not go down (see Cars).")
        if p["count"] == "TOTAL":
            grows = "its nudge count grows by 1"
        else:
            grows = ("its nudge count goes back to 0 when at least one passenger boarded it in that step, and grows "
                     "by 1 when none did")
        count = ("Each car has a nudge count, which is 0 at tick 0 and goes back to 0 each time the car closes its "
                 "door, at its `CLOSE` event. In each doors step in which an `OPEN` car takes its turn by the rules "
                 f"of Cars, without nudging, right after the boarding, {grows}.")
        nudge = ("In the doors step, when the turn of an `OPEN` car comes, before any passenger boards it, the car "
                 f"nudges when its nudge count is {p['limit']} or more and its open ticks are above 0, whatever "
                 "gave it those open ticks: the simulator writes `NUDGE <car>`, and the car closes its door at once "
                 "(see Cars). Nobody boards it in that doors step, and it takes no other part of the step: its open "
                 "ticks and its nudge count do not change before it closes.")
        parts = [obstructed, count, nudge]
        if spec.has("doortime"):
            parts.append("With the rules of Doortime, a car that nudges begins to close its door, and it can "
                         "reopen like any `CLOSING` car (see Doortime). A car that reopens has not closed its door, "
                         "so it keeps its nudge count.")
        return "A car whose door has been held open too long nudges: it closes its door whatever keeps it open.\n\n" \
            + "\n\n".join(parts)

    def events(self, spec, p):
        return [Event("NUDGE", "car", "The car closed its door because it had been open too long.")]

    def door_rules(self, spec, p):
        return ["Its open ticks do not go down in a doors step in which it is obstructed, and a car whose door has "
                "been open too long nudges (see Nudging)."]

    def step_notes(self, spec, p):
        return {"DOORS": ["An open car whose door has been open too long nudges at the start of its turn, before "
                          "any boarding (see Nudging)."]}

    def car_fields(self, spec, p):
        return ["`<nudges>` is the number of `NUDGE` events of the car"]

    def shape_calls(self, gen, p, focus):
        crowd_calls(gen, focus and gen.chance(0.7))
