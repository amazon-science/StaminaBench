"""Door log (see engine/features/doorlog.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.occupancy import car_state_names
from staminabench.benchmarks.elevator_sim.texts import and_list, quoted

USES = ("ANY", "BOARD")


def use_summary(use: str) -> str:
    return {"ANY": "`BOARD` and `ALIGHT` events", "BOARD": "only `BOARD` events"}[use]


class DoorlogDef(FeatureDef):
    NAME = "doorlog"
    TITLE = "Door log"
    ADDED = ("The CAR lines of the report now count the door cycles of each car, the wasted ones and the longest one, "
             "and the ticks in which its door was open and no passenger used it")

    def sample_params(self, spec, rnd):
        return {"use": rnd.choice(USES)}

    def param_changes(self, spec, p, rnd):
        use = "BOARD" if p["use"] == "ANY" else "ANY"
        return [ParamChange("use", use, f"The door log now counts {use_summary(use)} as uses of the door, instead of "
                                        f"{use_summary(p['use'])}")]

    def section(self, spec, p):
        cycle = ("A door cycle of a car begins at each `OPEN` event of the car and ends at the next `CLOSE` event of "
                 "that car. Its length is c − o, where o is the tick of its `OPEN` event and c is the tick of its "
                 "`CLOSE` event; it is 0 when the car opens and closes its door in the same tick. A door cycle that "
                 "has not ended when the simulation ends counts in none of the fields of this section.")
        notes = []
        if spec.has("doortime"):
            notes.append("With the rules of Doortime, a door cycle begins at the `OPEN` event, when the door is open, "
                         "not at the `OPENING` event, and it ends at the `CLOSE` event, at the end of the closing "
                         "ticks, so that its length includes the ticks in which the car is `CLOSING`. A car that "
                         "reopens (see Doortime) writes no `OPEN` event and stays in the same door cycle.")
            if spec.has("service") and spec.param("service", "mode") == "NOW":
                notes.append("A car that becomes `OPEN` without an `OPEN` event, as a SERVICE command found it "
                             "`OPENING` (see Doortime), begins no door cycle, and the `CLOSE` event that follows ends "
                             "none.")
        if spec.has("breakdowns"):
            notes.append("A car that breaks down while its door is open stays in its door cycle while it is broken "
                         "(see Breakdowns).")
        if notes:
            cycle += " " + " ".join(notes)
        if p["use"] == "ANY":
            use = ("A passenger uses the door of a car when the simulator writes a `BOARD` or an `ALIGHT` event that "
                   "names the car, whatever rule made it write the event. The riders who alight right after an `OPEN` "
                   "event (see Cars) use the door in the door cycle that this event begins.")
        else:
            use = ("A passenger uses the door of a car when the simulator writes a `BOARD` event that names the car, "
                   "whatever rule made it write the event. An `ALIGHT` event is not a use of the door.")
        if spec.has("fire") and spec.param("fire", "riders") == "LEAVE":
            use += " An `EVACUATE` event (see Fire) is not a use of the door."
        use += (" A door cycle is wasted when no passenger used the door of its car from its `OPEN` event to its "
                "`CLOSE` event.")
        others = [s for s in car_state_names(spec) if s != "OPEN"]
        quiet = ("In the tally step of each tick, after the rules that the Ticks section gives before this one in "
                 "that step, each car that is `OPEN` at that moment adds 1 to its quiet ticks when no passenger used "
                 "its door at that tick, in any step of the tick. A car in any other state, "
                 f"{and_list(quoted(others), 'or')}, adds nothing. The tick at which the simulation ends has no tally "
                 "step.")
        return "\n\n".join([cycle, use, quiet])

    def step_notes(self, spec, p):
        return {"TALLY": ["Then each open car counts a quiet tick when no passenger used its door at that tick (see "
                          "Door log)."]}

    def car_fields(self, spec, p):
        return ["`<cycles>` is the number of door cycles of the car that ended (see Door log)",
                "`<wasted>` is the number of those door cycles that were wasted",
                "`<longest>` is the largest length of those door cycles, or 0 when cycles is 0",
                "`<quiet>` is the number of quiet ticks of the car (see Door log)"]
