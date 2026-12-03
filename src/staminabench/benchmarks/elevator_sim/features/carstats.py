"""Car statistics (see engine/features/carstats.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.groups import EACH_ONCE, counting_titles

CARRIED = ("BOARDS", "FLOORS")
MOVINGS = ("ALL", "LOADED")


def carried_text(carried: str) -> str:
    if carried == "BOARDS":
        return "the number of its `BOARD` events"
    return "its rider floors (see Car statistics)"


class CarstatsDef(FeatureDef):
    NAME = "carstats"
    TITLE = "Car statistics"
    ADDED = ("The CAR lines of the report now count the departures, halts and riders of each car and its ticks by "
             "state")

    def sample_params(self, spec, rnd):
        return {"carried": rnd.choice(CARRIED), "moving": rnd.choice(MOVINGS)}

    def param_changes(self, spec, p, rnd):
        carried = "FLOORS" if p["carried"] == "BOARDS" else "BOARDS"
        moving = "LOADED" if p["moving"] == "ALL" else "ALL"
        return [
            ParamChange("carried", carried, "The field carried of a CAR line now counts "
                        + ("the rider floors of the car, instead of its `BOARD` events" if carried == "FLOORS" else
                           "the `BOARD` events of the car, instead of its rider floors")),
            ParamChange("moving", moving, "The field moving of a CAR line now counts "
                        + ("only the ticks in which the car moves with at least one rider, instead of every tick in "
                           "which it moves" if moving == "LOADED" else
                           "every tick in which the car moves, instead of only those in which it has a rider")),
        ]

    def section(self, spec, p):
        moving = ("a `MOVING` car adds 1 to moving" if p["moving"] == "ALL" else
                  "a `MOVING` car that has at least one rider adds 1 to moving, and a `MOVING` car with no riders "
                  "adds to none of them")
        other = "a car in any other state"
        if spec.has("service"):
            other += ", such as `OUT` (see Service),"
        parts = [
            "The car statistics are the fields departs to idle of the CAR lines (see Report). The `DEPART`, `HALT` "
            "and `BOARD` events of a car are the events of those names that name the car, from the start of the "
            "run, whatever rule made the simulator write them.",
            "In the tally step of each tick, after every other rule of that step, every car adds 1 to one of its "
            f"counts moving, open and idle, by its state at that moment: {moving}, an `OPEN` car adds 1 to open, an "
            f"`IDLE` car adds 1 to idle, and {other} adds to none of them. The tick at which the simulation ends "
            "has no tally step and counts in none of them.",
        ]
        if p["carried"] == "FLOORS":
            if counting_titles(spec):  # the engine counts the passengers who ride in the car
                carried = ("the number of passengers who ride in it as it reaches the floor, before any of them "
                           f"alights there, {EACH_ONCE};")
            else:
                carried = ("the number of riders it carried to that floor, which are its riders as it reaches the "
                           "floor, before any of them alights there;")
            parts.append("The rider floors of a car are 0 at the start. Each time the car reaches a floor while it "
                         f"moves, its rider floors grow by {carried} it does not matter whether the car then stops, "
                         "goes on or halts there.")
        return "\n\n".join(parts)

    def step_notes(self, spec, p):
        return {"TALLY": ["Then every car counts the tick by its state (see Car statistics)."]}

    def car_fields(self, spec, p):
        moving = ("`MOVING`" if p["moving"] == "ALL" else "`MOVING` with at least one rider")
        return [
            "`<departs>` is the number of its `DEPART` events",
            "`<halts>` is the number of its `HALT` events",
            f"`<carried>` is {carried_text(p['carried'])}",
            ("`<most>` is the largest number of passengers who rode in the car right after one of its `BOARD` "
             f"events, {EACH_ONCE}, or 0 when no passenger boarded it" if counting_titles(spec) else
             "`<most>` is the largest number of riders that the car had right after one of its `BOARD` events, or 0 "
             "when no passenger boarded it"),
            f"`<moving>` is the number of ticks at whose tally step the car was {moving}",
            "`<open>` is the number of ticks at whose tally step the car was `OPEN`",
            "`<idle>` is the number of ticks at whose tally step the car was `IDLE`",
        ]
