"""Wait statistics (see engine/features/waitstats.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.service import waiting_again_refs
from staminabench.benchmarks.elevator_sim.texts import and_list

BYS = ("FLOOR", "CALL")
FLOORS = ("ALL", "USED")


class WaitstatsDef(FeatureDef):
    NAME = "waitstats"
    TITLE = "Wait statistics"
    ADDED = ("The report now has wait statistics per floor: the waits that began there, the boardings that ended "
             "them and their lengths")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"by": rnd.choice(BYS), "floors": rnd.choice(FLOORS)}

    def param_changes(self, spec, p, rnd):
        by = "CALL" if p["by"] == "FLOOR" else "FLOOR"
        floors = "USED" if p["floors"] == "ALL" else "ALL"
        return [
            ParamChange("by", by, "The wait statistics now have "
                        + ("a line per floor and direction, instead of a line per floor" if by == "CALL" else
                           "a line per floor, instead of a line per floor and direction")),
            ParamChange("floors", floors, "The wait statistics now "
                        + ("leave out the lines in which no wait began, instead of having every line"
                           if floors == "USED" else
                           "have every line, also those in which no wait began, instead of leaving them out")),
        ]

    def section(self, spec, p):
        again = ("A passenger who begins to wait more than once has one wait each time, each one counted at the "
                 "floor and in the direction of its own `CALL` event")
        refs = waiting_again_refs(spec)
        if refs:
            again += (", such as a rider who alights before its destination and begins to wait at that floor (see "
                      f"{and_list(refs)})")
        other = "A wait that ends in another way"
        if spec.has("patience"):
            other += ", such as when the passenger gives up (see Patience),"
        if p["by"] == "FLOOR":
            where = "floor"
            waits = "The waits of a floor are the waits that began at that floor, in either direction."
        else:
            where = "floor and direction"
            waits = "The waits of a floor and direction are the waits that began at that floor in that direction."
        return "\n\n".join([
            "The wait statistics count the waits of the passengers at the floors. Each `CALL` event begins a wait "
            "of its passenger, at the floor and in the direction of the event, which do not change during the wait. "
            "The wait ends when the passenger leaves the waiting line of that floor, whatever the reason, also when "
            f"it leaves in the same step as its `CALL` event. {again}. The length of a wait that ends when the "
            "passenger boards "
            "a car is b − c, where c is the tick of its `CALL` event and b is the tick of its `BOARD` event; it is 0 "
            "when the passenger boards in the tick in which it began to wait. "
            f"{other} and a wait that has not ended when the simulation ends count only in the field calls below.",
            f"{waits} For each {where}, calls is the number of its waits, boarded is the number of its waits that "
            "ended with a `BOARD` event, total is the sum of the lengths of those boarded waits, and max is the "
            "largest of those lengths, or 0 when boarded is 0.",
        ])

    def report_lines(self, spec, p):
        if p["by"] == "FLOOR":
            line = ("A line per floor, from floor 0 up: `FLOOR <floor> <calls> <boarded> <total> <max>`, with the "
                    "wait statistics of the floor (see Wait statistics).")
            skip = " A floor whose calls is 0 gets no line."
        else:
            line = ("A line per floor and direction, from floor 0 up, and at each floor first `UP` and then `DOWN`, "
                    f"except `DOWN` at floor 0 and `UP` at floor {spec.top()}: `FLOOR <floor> <direction> <calls> "
                    "<boarded> <total> <max>`, with the wait statistics of the floor and direction (see Wait "
                    "statistics).")
            skip = " A floor and direction whose calls is 0 get no line."
        return [line + (skip if p["floors"] == "USED" else "")]
