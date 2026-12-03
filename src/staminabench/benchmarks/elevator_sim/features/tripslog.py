"""Trip logs (see engine/features/tripslog.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange

FLOORS = ("REACHED", "PASSED")
TICKS = ("FIRST_BOARD", "LAST_ALIGHT")


def tick_summary(tick: str) -> str:
    return {"FIRST_BOARD": "the tick of its first `BOARD` event", "LAST_ALIGHT": "the tick of its last `ALIGHT` event"}[
        tick]


def floors_summary(floors: str) -> str:
    return {"REACHED": "every floor that its car reached while it rode it",
            "PASSED": "only the floors that its car went on past while it rode it"}[floors]


class TripslogDef(FeatureDef):
    NAME = "tripslog"
    TITLE = "Trip logs"
    ADDED = "The PASSENGER lines of the report now log the boardings of each passenger and the floors it rode"

    def sample_params(self, spec, rnd):
        return {"floors": rnd.choice(FLOORS), "tick": rnd.choice(TICKS)}

    def param_changes(self, spec, p, rnd):
        floors = "PASSED" if p["floors"] == "REACHED" else "REACHED"
        tick = "LAST_ALIGHT" if p["tick"] == "FIRST_BOARD" else "FIRST_BOARD"
        return [
            ParamChange("floors", floors, f"The field floors of a PASSENGER line now counts {floors_summary(floors)}, "
                                          f"instead of {floors_summary(p['floors'])}"),
            ParamChange("tick", tick, f"The field tick of a PASSENGER line is now {tick_summary(tick)}, instead of "
                                      f"{tick_summary(p['tick'])}"),
        ]

    def section(self, spec, p):
        again = []
        if spec.has("service") and spec.param("service", "mode") == "NOW":
            again.append("one who alights before its destination and waits again (see Service)")
        if spec.has("errands"):
            again.append("one who travels back after its errand (see Errands)")
        events = ("The trip log of a passenger is the fields boards, car, tick and floors of its PASSENGER line (see "
                  "Report). The `BOARD` and `ALIGHT` events of a passenger are the events of those names that name "
                  "it, from the start of the run, whatever rule made the simulator write them, and a passenger who "
                  "boards more than once counts every one of its `BOARD` events"
                  + (", such as " + " or ".join(again) if again else "") + ".")
        if spec.has("fire") and spec.param("fire", "riders") == "LEAVE":
            events += " An `EVACUATE` event (see Fire) is not an `ALIGHT` event."
        if spec.has("stairs"):
            events += " An `ARRIVE` event (see Stairs) is not an `ALIGHT` event."
        if spec.has("groups"):
            events += (" A group (see Groups) has the trip log of its passenger: its companions add nothing to it.")
        if p["floors"] == "REACHED":
            floors = ("The floors of a passenger are 0 at the start. Each time a car reaches a floor while it moves "
                      "(see Cars), the floors of each of its riders as it reaches that floor, before any of them "
                      "alights or leaves the car there, grow by 1, whether the car then stops and opens there, goes "
                      "on or halts. So a rider who alights at that floor counts it too.")
        else:
            floors = ("The floors of a passenger are 0 at the start. Each time a car that reaches a floor while it "
                      "moves goes on toward the next floor (see Cars), the floors of each of its riders grow by 1. A "
                      "floor at which the car stops and opens its door or halts does not count, so the floor where a "
                      "passenger alights never counts.")
            if spec.has("fire"):
                floors += (" A car under recall that turns back at a floor goes on toward the next floor there, so "
                           "that the floor counts (see Fire).")
        if spec.has("stairs"):
            floors += " The floors that a passenger walks by the stairs (see Stairs) do not count."
        return "\n\n".join([events, floors])

    def passenger_fields(self, spec, p):
        if p["tick"] == "FIRST_BOARD":
            tick = "`<tick>` is the tick of its first `BOARD` event, or `-` when it never boarded"
        else:
            tick = "`<tick>` is the tick of its last `ALIGHT` event, or `-` when it never alighted"
        return [
            "`<boards>` is the number of its `BOARD` events",
            "`<car>` is the car of its last `BOARD` event, or `-` when it never boarded",
            tick,
            "`<floors>` is the number of floors that it rode, its floors (see Trip logs)",
        ]
