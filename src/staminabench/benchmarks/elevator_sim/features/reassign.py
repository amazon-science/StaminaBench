"""Reassign (see engine/features/reassign.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.groups import EACH_ONCE, counting_titles

MODES = ("AWAY", "FAR", "FULL")
GAPS = (2, 3, 4)
MODE_SUMMARIES = {
    "AWAY": "A hall call is now taken from its car when the car moves away from the floor of the call",
    "FAR": "A hall call is now taken from its car when another car is much nearer to the floor of the call",
    "FULL": "A hall call is now taken from its car when the car is full",
}

REASSIGN_EVENT = Event("REASSIGN", "floor, direction, car, car",
                       "The hall call of the floor in the direction was taken from the first car, which had it, and "
                       "is assigned to the second car.")


def other_cars(spec, relative: str, rest: str) -> str:
    """The cars other than the car of a call, that can take it, with a relative clause: `relative` (that, whose)
    and the rest of the clause."""
    from staminabench.benchmarks.elevator_sim.describe import restricted
    if restricted(spec):
        return f"the cars other than its car that can take the call and {relative} {rest}"
    return f"the cars other than its car {relative} {rest}"


def choice_text(spec, among: str) -> str:
    """How the new car of a reassigned call is chosen and what is written, for a reassignment among `among`."""
    text = (f"the new car is chosen among {among} in the same way as the car of a call with no car is chosen among "
            "the cars that can take it (see Dispatch policy). The simulator writes `REASSIGN <floor> <direction> "
            "<old> <new>`, with the car that had the call and the new car, the call loses its old car, and it is "
            "assigned to the new car, with its `ASSIGN` event.")
    if spec.policy == "ROUND":
        text += (" With the policy `ROUND`, a call that the policy reassigns counts as a call that the policy "
                 "assigned: the next call that the policy assigns goes to the first car that can take it after the "
                 "new car.")
    return text


def better_text(spec, p) -> str:
    if p["mode"] == "AWAY":
        return ("A car moves away from a floor when it is `MOVING` and that floor is its floor or is beyond its "
                "floor in the opposite of its direction. The floor of a car is the floor where it is, or, while it "
                "moves, the floor that it last reached or departed from. When the car of the call moves away from "
                "the floor of the call, the better cars are "
                f"{other_cars(spec, 'that', 'do not move away from the floor of the call')}; otherwise the call has "
                "no better car.")
    if p["mode"] == "FAR":
        gap = p["gap"]
        near = f"floor is nearer to the floor of the call than the floor of its car by at least {gap} floors"
        return (f"The better cars are {other_cars(spec, 'whose', near)}: their distance to the floor of the call is "
                f"at most the distance of the floor of its car to it minus {gap}. The floor of a car is the floor "
                "where it is, or, while it moves, the floor that it last reached or departed from.")
    c = spec.capacity
    if counting_titles(spec):  # the engine counts the passengers who ride in a car, not its riders count
        room = f"fewer than {c} passengers ride"
        return (f"When {c} passengers ride in the car of the call, {EACH_ONCE}, the better cars are "
                f"{other_cars(spec, 'in which', room)}, counted in the same way; otherwise the call has no better "
                "car. The riders count of a car does not matter for this rule.")
    room = f"have fewer than {c} riders"
    return (f"When the car of the call has {c} riders, the better cars are "
            f"{other_cars(spec, 'that', room)}; otherwise the call has no better car.")


class ReassignDef(FeatureDef):
    NAME = "reassign"
    TITLE = "Reassign"
    ADDED = "A hall call can now be taken from its car and assigned to a better car"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES), "gap": rnd.choice(GAPS)}

    def param_changes(self, spec, p, rnd):
        changes = [ParamChange("mode", m, MODE_SUMMARIES[m]) for m in MODES if m != p["mode"]]
        if p["mode"] == "FAR":
            gap = rnd.choice([g for g in GAPS if g != p["gap"]])
            changes.append(ParamChange("gap", gap, f"A hall call is now taken from its car when another car is "
                                                   f"nearer to its floor by at least {gap} floors instead of "
                                                   f"{p['gap']}"))
        return changes

    def section(self, spec, p):
        return ("At the start of the assignment step, before the hall calls with no car are assigned, the simulator "
                "checks each hall call that is on and assigned to a car, one by one, in the order of the waiting "
                "numbers of their first passengers, the smallest first. The calls to check are taken at the start "
                "of the step, and each of them is checked once. For each, the simulator finds the better cars of "
                "the call, which depend on the car that has the call at that moment:\n\n"
                f"{better_text(spec, p)}\n\n"
                "When the call has no better car, it keeps its car. Otherwise it is reassigned: "
                f"{choice_text(spec, 'its better cars')}\n\n"
                "The car that had the call is never one of its better cars, so a call never goes back to that car in "
                "the check that took it from that car; it can go back to it in a later step"
                + (", and in the same step by the checks of Call age, which come after the checks of this section "
                   "(see Call age)" if spec.has("callage") else "")
                + ". A reassignment counts "
                "for the calls checked after it and for the rest of the assignment step, as an assignment does.")

    def call_rules(self, spec, p):
        return ["At the start of the assignment step, a call can be taken from its car and assigned to a better car "
                "(see Reassign)."]

    def events(self, spec, p):
        return [REASSIGN_EVENT]

    def step_notes(self, spec, p):
        return {"ASSIGNMENT": ["Before the calls with no car are assigned, the calls that have a car are checked "
                               "and can be reassigned (see Reassign)."]}

    def car_fields(self, spec, p):
        return ["`<lost>` is the number of calls that the checks of the section Reassign took from the car"]
