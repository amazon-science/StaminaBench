"""Spread (see engine/features/spread.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.downpeak import (car_rules_texts, end_check_text, end_note,
                                                                    express_sentence, free_conditions, no_reason_text,
                                                                    peak_rule, peak_sent_text)
from staminabench.benchmarks.elevator_sim.features.parking import end_moments, on_the_way, spread_calls
from staminabench.benchmarks.elevator_sim.texts import and_list

MOVES = ("UP", "HALF")
STAYS = ("FIRST", "OLDEST")


def floors_of_cars() -> str:
    return ("The floor of every car counts, whatever its state, and the floor of a moving car is the floor that it "
            "last reached or departed from.")


class SpreadDef(FeatureDef):
    NAME = "spread"
    TITLE = "Spread"
    ADDED = "Idle cars that stand at the same floor now spread out over the building"

    def sample_params(self, spec, rnd):
        return {"move": rnd.choice(MOVES), "stays": rnd.choice(STAYS)}

    def param_changes(self, spec, p, rnd):
        move = ("A car that spreads out now goes halfway into the larger gap between the cars, instead of to the "
                "nearest floor above with no car" if p["move"] == "UP" else
                "A car that spreads out now goes to the nearest floor above with no car, instead of halfway into the "
                "larger gap between the cars")
        stays = ("Of the idle cars that stand at the same floor, the one that stays is now the one free the longest, "
                 "instead of the first in car order" if p["stays"] == "FIRST" else
                 "Of the idle cars that stand at the same floor, the one that stays is now the first in car order, "
                 "instead of the one free the longest")
        return [ParamChange("move", "HALF" if p["move"] == "UP" else "UP", move),
                ParamChange("stays", "OLDEST" if p["stays"] == "FIRST" else "FIRST", stays)]

    def floor_text(self, spec, p) -> str:
        if p["move"] == "UP":
            text = ("The spread floor of a car at floor f is the lowest floor above f that is not the floor of any "
                    "car; when every floor above f is the floor of a car, it is the highest floor below f that is "
                    f"not the floor of any car. {floors_of_cars()}")
            express = express_sentence(spec, "takes only the floors that it serves in this rule, and when no floor "
                                             "that it serves is left, it has no spread floor.")
        else:
            text = (f"For a car at floor f, let a be the lowest floor above f that is the floor of a car, or the top "
                    f"floor, floor {spec.top()}, when the floor of no car is above f, and let b be the highest floor "
                    f"below f that is the floor of a car, or the lobby, floor 0, when the floor of no car is below f. "
                    f"{floors_of_cars()} When a − f is at least f − b, the spread floor of the car is "
                    "f + ⌊(a − f) / 2⌋; otherwise it is f − ⌊(f − b) / 2⌋. When that floor is f itself, the car has "
                    "no spread floor.")
            express = express_sentence(spec, "has no spread floor when the floor that this rule gives is a floor "
                                             "that it does not serve.")
        return text + (" " + express if express else "")

    def section(self, spec, p):
        stayer = ("the first in car order" if p["stays"] == "FIRST" else
                  "the one with the largest free count, and among those with equally large free counts, the first "
                  "in car order")
        free = (f"A free car is a car that {and_list(free_conditions(spec))}. The free cars of a floor are the free "
                "cars whose floor is that floor.")
        parking = (", whose floor is not its parking floor (see Parking)," if spec.has("parking") else "")
        counts = ("Every car has a free count, which is 0 at tick 0. In the tally step (see Ticks), the rules of this "
                  "section begin with the free counts: which cars are free is decided once, at that moment, and each "
                  "car that is free then counts one more in its free count, while the free count of every other car "
                  "becomes 0. A car that becomes free in a tally step thus has the free count 1 in that step. The free "
                  "counts are counted in every tally step, even in one in which no car is sent away.")
        rule = (f"After the free counts, the free cars spread out. The car that stays at a floor is, of the free cars "
                f"of that floor, {stayer}. Each free car in car order that has another free car at its floor, "
                f"that is not the car that stays at its floor{parking} and that has a spread floor is sent away to "
                "its spread floor: the simulator writes `SPREAD <car> <floor>`, with its spread floor, and the car is "
                "spreading to that floor from then on. The car that stays at a floor is never sent away, and the "
                "cars that are sent away in this step still count as free cars of their floor for the cars after "
                "them. A car that is sent away does not change the floors that count for the cars after it either, "
                "so that the free cars of a floor that are sent away all get the same spread floor"
                + (", the express car aside." if spec.has("express") else "."))
        spreading = ("While a car is spreading, the floor that it is spreading to is one of its stops (see Cars). "
                     "So the departure step sends it toward that floor by the rules of that step"
                     f"{on_the_way(spec)}. A car stops spreading, without an event, at the first of these moments: "
                     f"{end_moments(spec, 'it reaches the floor it is spreading to')}. When a spreading car reaches "
                     "the floor it is spreading to in the motion step, it stops spreading at once, before the rules "
                     f"of Cars decide whether it stops at that floor. {no_reason_text('that floor')} "
                     f"{end_check_text('spreading')}")
        parts = [free, counts + "\n\n" + rule, self.floor_text(spec, p), spreading]
        meetings = []
        peak = peak_rule(spec, "no car is sent away")
        if peak:
            sent = peak_sent_text(spec)
            meetings.append(f"{peak} {sent[0].upper()}{sent[1:]} has a stop, so it is not free.")
        if spec.has("parking"):
            meetings.append(
                "Parking wins over spreading: a car at its parking floor is never sent away, even when it is not "
                "the car that stays at its floor (see Parking). In the tally step, the cars park before they spread "
                "(see Ticks): a parking car has a stop, so it is not free, and a spreading car has a stop, so it "
                "does not park.")
        if spec.has("homing"):
            meetings.append("In the tally step, the cars go home before they spread (see Ticks): a homing car has a "
                            "stop, so it is not free, and a spreading car has a stop, so its homing count becomes 0 "
                            "(see Homing).")
        if spec.has("nightmode"):
            meetings.append("In the tally step, idle cars go to rest before they spread (see Ticks): a resting car is "
                            "not free, so its free count becomes 0 and it never counts for the car that stays at its "
                            "floor, but its floor counts for the spread floors.")
        meetings += car_rules_texts(spec, "it can be free and be sent away", "spreading", "is free",
                                    "the floor it is spreading to")
        if meetings:
            parts.append(" ".join(meetings))
        return "\n\n".join(parts)

    def events(self, spec, p):
        return [Event("SPREAD", "car, floor", "The car was sent away from a floor where another idle car stands, to "
                                              "the floor.")]

    def stops_text(self, spec, p):
        return ["the floor that it is spreading to while it is spreading (see Spread)"]

    def step_notes(self, spec, p):
        return {"END": [end_note(spec, "spreading", "Spread")],
                "TALLY": ["Then the cars count their free counts, and the idle cars that stand at the same floor spread out (see Spread)."]}

    def car_fields(self, spec, p):
        return ["`<spreads>` is the number of `SPREAD` events of the car"]

    def shape_calls(self, gen, p, focus):
        if not focus:
            return
        meet = gen.floor()  # a floor where many trips end, so that the cars meet there
        for call in gen.calls:
            if gen.chance(0.5) and call.origin != meet:
                call.dest = meet
        spread_calls(gen, 3, 8, 0.3)
