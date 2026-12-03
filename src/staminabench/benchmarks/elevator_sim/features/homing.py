"""Homing (see engine/features/homing.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.downpeak import (car_rules_texts, end_check_text, end_note,
                                                                    express_sentence, no_reason_text, peak_rule,
                                                                    peak_sent_text)
from staminabench.benchmarks.elevator_sim.features.parking import end_moments, on_the_way, spread_calls

TIES = ("LOW", "NEAR")
FULLS = ("STAY", "NEXT")


def tie_text(p) -> str:
    if p["ties"] == "LOW":
        return "the lowest one"
    return "the one nearest to the floor of the car, and among equally near ones, the lower one"


class HomingDef(FeatureDef):
    NAME = "homing"
    TITLE = "Homing"
    ADDED = "Cars that stand idle with no work now go home to the busiest floor"

    def sample_params(self, spec, rnd):
        return {"after": rnd.randint(2, 5), "ties": rnd.choice(TIES), "full": rnd.choice(FULLS)}

    def param_changes(self, spec, p, rnd):
        ties = ("Among equally busy floors, a car now goes home to the one nearest to it, instead of the lowest"
                if p["ties"] == "LOW" else
                "Among equally busy floors, a car now goes home to the lowest one, instead of the one nearest to it")
        full = ("When another car covers the busiest floor, a car now goes home to the busiest floor that no other "
                "car covers, instead of staying where it is" if p["full"] == "STAY" else
                "When another car covers the busiest floor, a car now stays where it is, instead of going home to "
                "the busiest floor that no other car covers")
        after = rnd.choice([v for v in range(2, 6) if v != p["after"]])
        return [ParamChange("ties", "NEAR" if p["ties"] == "LOW" else "LOW", ties),
                ParamChange("full", "NEXT" if p["full"] == "STAY" else "STAY", full),
                ParamChange("after", after, f"A car now goes home when its homing count is {after} or more, instead "
                                            f"of {p['after']} or more")]

    def floors_text(self, spec) -> str:
        zones = spec.has("zones")
        text = ("A car can go home only to a floor of its zone (see Zones)." if zones else
                "A car can go home to every floor.")
        express = express_sentence(spec, "can go home only to a floor that it serves"
                                   + (" and that is in its zone." if zones else "."))
        return text + (" " + express if express else "")

    def home_text(self, spec, p) -> str:
        if p["full"] == "STAY":
            return ("The busiest floor of a car is, among the floors that it can go home to whose busy count is "
                    "above 0, the one with the largest busy count, and among those with equally large busy counts, "
                    f"{tie_text(p)}. The busiest floor is the home floor of the car when it is not the floor of the "
                    "car and no other car covers it. Otherwise, and when no floor that the car can go home to has a "
                    "busy count above 0, the car has no home floor: it stays where it is, even when another floor "
                    "that it can go home to is covered by no other car.")
        return ("The home floor of a car is, among the floors that it can go home to whose busy count is above 0 and "
                "that are the floor of the car or that no other car covers, the one with the largest busy count, and "
                f"among those with equally large busy counts, {tie_text(p)}. The floor of the car stays in this "
                "choice even when another car covers it. When the floor chosen is the floor of the car, or when no "
                "floor is left, the car has no home floor.")

    def section(self, spec, p):
        busy = ("The busy count of a floor is the number of `CALL` events with that floor that the simulator has "
                "written so far in the run: each time a passenger begins to wait at a floor, for whatever reason "
                "(see Passengers), the busy count of that floor grows by 1, at its `CALL` event.")
        conditions = []
        if spec.has("nightmode"):
            conditions.append("it is not resting (see Night mode)")
        if spec.has("parking"):
            conditions.append("its floor is not its parking floor (see Parking)")
        extra = "".join(f", {c}" for c in conditions)
        count = ("Every car has a homing count, which is 0 at tick 0. In the tally step (see Ticks), each car in car "
                 "order takes these two rules, one after the other. First, when the car is `IDLE` and has no stops, "
                 "its homing count grows by 1; otherwise its homing count becomes 0. Then, when its homing count is "
                 f"{p['after']} or more{extra} and it has a home floor, the car goes home: the simulator writes "
                 "`HOME <car> <floor>`, with its home floor, and the car is homing to that floor from then on.")
        covers = ("Another car covers a floor when it is not `MOVING` and its floor is that floor, whatever its "
                  "other state, or when that floor is one of its stops. A moving car does not cover the floors that "
                  "it passes, only its stops. The home floor of a car is decided when the rules above come to it, so "
                  "that a car that went home earlier in the same step covers the floor it is homing to.")
        homing = ("While a car is homing, the floor that it is homing to is one of its stops (see Cars), and it does "
                  "not change while the car is homing, even when the home floor of the car changes. So the "
                  f"departure step sends it toward that floor by the rules of that step{on_the_way(spec)}. A car "
                  "stops homing, without an event, at the first of these moments: "
                  f"{end_moments(spec, 'it reaches the floor it is homing to')}. When a homing car reaches the floor "
                  "it is homing to in the motion step, it stops homing at once, before the rules of Cars decide "
                  f"whether it stops at that floor. {no_reason_text('that floor')} {end_check_text('homing')}")
        parts = [busy, self.floors_text(spec), count, covers + " " + self.home_text(spec, p), homing]
        meetings = []
        peak = peak_rule(spec, "no car goes home, but the homing counts grow and go back to 0 by the rules above")
        if peak:
            sent = peak_sent_text(spec)
            meetings.append(f"{peak} {sent[0].upper()}{sent[1:]} has a stop, so its homing count becomes 0.")
        if spec.has("parking"):
            meetings.append(
                "Parking wins over homing. A car whose floor is its parking floor does not go home, whatever its "
                "homing count. In the tally step, the cars park before they count their homing counts (see Ticks): "
                "a car that parks in that step has a stop when it counts its homing count, so its homing count "
                "becomes 0, and a homing car has a stop, so it does not park.")
        if spec.has("nightmode"):
            meetings.append(
                "A resting car does not go home, but its homing count grows by the rules above while it rests. In "
                "the tally step, idle cars go to rest before they count their homing counts (see Ticks), and a car "
                "that stops resting at a `DAY` can go home in that same step. A homing car has a stop, so it does "
                "not go to rest.")
        meetings += car_rules_texts(spec, "it can go home", "homing", "goes home", "the floor it is homing to")
        if meetings:
            parts.append(" ".join(meetings))
        return "\n\n".join(parts)

    def events(self, spec, p):
        return [Event("HOME", "car, floor", "The car began to go home: it goes to the floor, its home floor.")]

    def stops_text(self, spec, p):
        return ["the floor that it is homing to while it is homing (see Homing)"]

    def step_notes(self, spec, p):
        return {"END": [end_note(spec, "homing", "Homing")],
                "TALLY": ["Then each car counts its homing count and may go home (see Homing)."]}

    def car_fields(self, spec, p):
        return ["`<homes>` is the number of `HOME` events of the car"]

    def shape_calls(self, gen, p, focus):
        if not focus:
            return
        hot = gen.floor()  # a busy floor, where many trips start
        for call in gen.calls:
            if gen.chance(0.4) and call.dest != hot:
                call.origin = hot
        spread_calls(gen, p["after"] + 2, p["after"] + 8, 0.35)
