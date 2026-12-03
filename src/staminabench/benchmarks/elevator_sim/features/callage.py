"""Callage (see engine/features/callage.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.reassign import REASSIGN_EVENT, choice_text
from staminabench.benchmarks.elevator_sim.texts import later_groups

MOVES = ("ANY", "NEARER")
LIMITS = tuple(range(5, 11))


class CallageDef(FeatureDef):
    NAME = "callage"
    TITLE = "Call age"
    ADDED = "A hall call whose first passenger has waited long now becomes urgent and is served first"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice(LIMITS), "move": rnd.choice(MOVES)}

    def param_changes(self, spec, p, rnd):
        limit = rnd.choice([v for v in LIMITS if v != p["limit"] and abs(v - p["limit"]) <= 3])
        move = ("A call that has just become urgent is now taken from its car only for an idle car that is nearer to "
                "its floor" if p["move"] == "ANY" else
                "A call that has just become urgent is now taken from its car for any idle car")
        return [ParamChange("move", "NEARER" if p["move"] == "ANY" else "ANY", move),
                ParamChange("limit", limit, f"A hall call now becomes urgent when its first passenger has waited "
                                            f"{limit} ticks instead of {p['limit']}")]

    def section(self, spec, p):
        limit = p["limit"]
        after = (" and after the rules that the Ticks section gives before this one in that step"
                 + (", such as the give-ups of Patience" if spec.has("patience") else ""))
        nearer = (" whose floor is nearer to the floor of the call than the floor of its car"
                  if p["move"] == "NEARER" else "")
        floor = (" The floor of a car is the floor where it is, or, while it moves, the floor that it last reached or "
                 "departed from." if p["move"] == "NEARER" else "")
        reassign = " and after the checks of Reassign" if spec.has("reassign") else ""
        return (
            "The age of a waiting passenger is the number of ticks that it has waited at its floor since it last "
            "began to wait: it is 0 when the passenger begins to wait, and it grows by 1 each time the wait time of "
            "the passenger grows in the tally step. The age of a hall call that is on is the age of its first "
            f"passenger. A call is urgent while it is on and its age is at least {limit}.\n\n"
            f"In the tally step, after the wait times grow{after}, the simulator writes `URGENT <floor> <direction>` "
            f"for each hall call that is on and whose age is exactly {limit}, one after another in the order of the "
            "waiting numbers of their first passengers. When the first passenger of a call leaves the waiting line, "
            "the age of the call becomes the age of the next passenger of the call, which can be smaller, so that a "
            "call can stop being urgent and get a new `URGENT` event later, when the age of its new first passenger "
            f"reaches {limit}.\n\n"
            "In the assignment step of the next tick, at the start of the step, before the calls with no car are "
            f"assigned{reassign}, the simulator checks each call that had an `URGENT` event in that tally step and "
            "that is still urgent and assigned to a car, one by one, in the order of the waiting numbers of their "
            "first passengers."
            + (" A call that the checks of Reassign reassigned in this step is checked with its new car, and it can go "
               "back to the car that it had before them by this check." if spec.has("reassign") else "")
            + " When its car is `IDLE`, or `OPEN` at the floor of the call, the call keeps its car. "
            "Otherwise, whatever the state of its car"
            + (", also when it is `OPENING` or `CLOSING` at the floor of the call (see Doortime)"
               if spec.has("doortime") else "")
            + f", when at least one `IDLE` car{nearer} can take the call, the "
            f"call is reassigned: {choice_text(spec, 'those idle cars')} Otherwise the call keeps its car.{floor} A "
            "call is checked in this way only in the assignment step right after its `URGENT` event.")

    def order_rules(self, spec, p):
        rules = ["The urgent calls (see Call age) with no car are assigned before the other calls with no car; "
                 "within each of the two groups, the calls keep the order that the rules above give."
                 + later_groups(spec, "callage"),
                 "An urgent call goes to an idle car when it can: the policy picks among those of the cars it would "
                 "pick from by the rules above that are `IDLE`, and among all of them when none of them is idle."]
        if spec.has("priority") and spec.param("priority", "pick") == "NEAREST":
            rules.append("For an urgent priority call, the car nearest to its floor that the rules of Priority give "
                         "is the nearest of the idle cars that this rule leaves, when one of them is idle.")
        return rules

    def events(self, spec, p):
        return [Event("URGENT", "floor, direction", "The hall call of the floor in the direction has just become "
                                                    "urgent."), REASSIGN_EVENT]

    def step_notes(self, spec, p):
        before = ("After the checks of Reassign and before the calls with no car are assigned"
                  if spec.has("reassign") else "Before the calls with no car are assigned")
        return {"ASSIGNMENT": [f"{before}, the calls that have just become urgent are checked and can be reassigned "
                               "(see Call age)."],
                "TALLY": ["Then the hall calls whose first passenger has waited long enough become urgent (see Call "
                          "age)."]}

    def report_lines(self, spec, p):
        return ["`URGENT_CALLS <urgent> <moved>`, where urgent is the number of `URGENT` events and moved is the "
                "number of calls that the checks of the section Call age reassigned."]
