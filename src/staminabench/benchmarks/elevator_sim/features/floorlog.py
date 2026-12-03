"""Floor log (see engine/features/floorlog.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list

ORDERS = ("FLOOR", "BUSY")
FLOORS = ("ALL", "USED")


def order_summary(order: str) -> str:
    return {"FLOOR": "from floor 0 up",
            "BUSY": "by the number of `OPEN` events of their floors, the largest first"}[order]


def floors_summary(floors: str) -> str:
    return {"ALL": "has a line for every floor, also the floors whose counts are all 0",
            "USED": "leaves out the floors whose counts are all 0"}[floors]


def early_alights(spec):
    """The cases, by the features of the spec, in which a rider alights at a floor that is not its destination."""
    cases = []
    if spec.has("cancel") and spec.param("cancel", "riders") == "NEXT":
        cases.append("a rider whose cancel is pending (see Cancel)")
    if spec.has("service") and spec.param("service", "mode") == "NOW":
        cases.append("a rider of a car that is going out of service (see Service)")
    if spec.has("fire") and spec.param("fire", "riders") == "WAIT":
        cases.append("a rider of a car under recall at the recall floor (see Fire)")
    return cases


class FloorlogDef(FeatureDef):
    NAME = "floorlog"
    TITLE = "Floor log"
    ADDED = "The report now has a floor log: the openings by direction, the halts and the alightings at each floor"

    def sample_params(self, spec, rnd):
        return {"order": rnd.choice(ORDERS), "floors": rnd.choice(FLOORS)}

    def param_changes(self, spec, p, rnd):
        order = "BUSY" if p["order"] == "FLOOR" else "FLOOR"
        floors = "USED" if p["floors"] == "ALL" else "ALL"
        return [
            ParamChange("order", order, f"The `FLOORLOG` lines now come {order_summary(order)}, instead of "
                                        f"{order_summary(p['order'])}"),
            ParamChange("floors", floors, f"The floor log now {floors_summary(floors)}, instead of "
                                          f"{'leaving them out' if floors == 'ALL' else 'having a line for each'}"),
        ]

    def section(self, spec, p):
        alights = ("alights is the number of `ALIGHT` events written while the car of the event was at that floor, "
                   "whether the passenger alighted at its destination or not")
        cases = early_alights(spec)
        if cases:
            alights += f", such as {and_list(cases, 'or')}"
        parts = [
            "The floor log counts, for each floor, the `OPEN`, `HALT` and `ALIGHT` events that happened there, from "
            "the start of the run, whatever car they name and whatever rule made the simulator write them. For each "
            "floor, up, down and none are the numbers of `OPEN` events at that floor with the direction `UP`, "
            f"`DOWN` and `NONE`, halts is the number of `HALT` events at that floor, and {alights}. Each event counts "
            "1."
        ]
        notes = []
        if spec.has("groups"):
            notes.append("The `ALIGHT` event of a group counts 1, like any other `ALIGHT` event (see Groups).")
        if spec.has("doortime"):
            notes.append("`OPENING` and `REOPEN` events are not `OPEN` events and count in none of these numbers "
                         "(see Doortime).")
        if spec.has("fire") and spec.param("fire", "riders") == "LEAVE":
            notes.append("A rider who leaves the car with an `EVACUATE` event (see Fire) writes no `ALIGHT` event, "
                         "so it counts in none of these numbers.")
        if spec.has("stairs"):
            notes.append("A passenger who arrives by the stairs (see Stairs) writes no `ALIGHT` event, so it counts in "
                         "none of these numbers.")
        if spec.has("bypass"):
            notes.append("A `BYPASS` event is not a `HALT` event: a car that bypasses a floor (see Bypass) counts in "
                         "halts only when it then halts there, by its `HALT` event.")
        if notes:
            parts.append(" ".join(notes))
        return "\n\n".join(parts)

    def report_lines(self, spec, p):
        line = "`FLOORLOG <floor> <up> <down> <none> <halts> <alights>`, with the counts of the floor (see Floor log)."
        if p["order"] == "FLOOR":
            text = f"A line per floor, from floor 0 up: {line}"
        else:
            text = (f"A line per floor: {line} The lines are sorted by the number of `OPEN` events of their floor, "
                    "up + down + none, the largest first, and the lines of floors with equal numbers come from the "
                    "lowest floor up.")
        if p["floors"] == "USED":
            text += " A floor whose five counts are all 0 gets no line."
        return [text]
