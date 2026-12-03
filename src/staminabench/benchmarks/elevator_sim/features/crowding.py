"""Crowding (see engine/features/crowding.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list

MODES = ("TICK", "ROOM")
CROWDS = (3, 4)


def counted(spec) -> bool:
    """Whether the Cars section defines the riders count of a car (see Groups and Wheelchair)."""
    return spec.has("groups") or spec.has("wheelchair")


def equal_tie(spec) -> str:
    if spec.ties == "ORDER":
        return "Among cars equal on both, the first in car order gets it."
    return ("Among cars equal on both, an idle car comes before a car that is not idle, and among cars that are both "
            "idle or both not idle, the first in car order gets it.")


def crowd_calls(gen, focus: bool, size: int) -> None:
    """In focus, `size` to `size` + 2 passengers gather at one or two floors within two ticks, so that floors become
    crowded."""
    if not focus or len(gen.calls) < size:
        return
    for _ in range(gen.rnd.choice((1, 1, 2))):
        floor = gen.floor()
        lead = gen.rnd.choice(gen.calls)
        for call in gen.rnd.sample(gen.calls, min(len(gen.calls), gen.rnd.randint(size, size + 2))):
            call.origin = floor
            if call.dest == floor:
                call.dest = gen.other_floor(floor)
            call.tick = lead.tick + gen.rnd.randint(0, 1)
    gen.calls.sort(key=lambda c: c.tick)


class CrowdingDef(FeatureDef):
    NAME = "crowding"
    TITLE = "Crowding"
    ADDED = "A floor where many passengers wait is now crowded, and its hall calls are assigned first"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"crowd": rnd.choice(CROWDS), "mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        if p["mode"] == "TICK":
            mode = ParamChange("mode", "ROOM", "A hall call of a crowded floor now goes to the car with the fewest "
                                               "riders, and a car that opens at a crowded floor no longer gets 1 more "
                                               "open tick")
        else:
            mode = ParamChange("mode", "TICK", "A car that opens at a crowded floor now gets 1 more open tick, and a "
                                               "hall call of a crowded floor now goes to the car that the dispatch "
                                               "policy picks")
        crowd = 7 - p["crowd"]
        return [mode, ParamChange("crowd", crowd, f"A floor is now crowded when at least {crowd} passengers wait "
                                                  f"there, instead of {p['crowd']}")]

    def section(self, spec, p):
        n = p["crowd"]
        group = (" A group (see Groups) counts as one passenger, whatever the number of its companions."
                 if spec.has("groups") else "")
        check = ("Each floor is crowded or not; no floor is crowded at tick 0. At the end of the commands step, "
                 "after the commands of the tick and after the rules that the Ticks section gives before this one in "
                 "that step, the simulator checks the floors one by one, from floor 0 up. A floor that is not crowded "
                 f"and whose waiting line holds at least {n} passengers becomes crowded: the simulator writes "
                 f"`CROWDED <floor>`. A crowded floor whose waiting line holds fewer than {n} passengers is no longer "
                 "crowded: the simulator writes `CLEARED <floor>`. Every passenger in the waiting line counts, "
                 f"whatever its direction.{group} A floor stays crowded, or not crowded, from one check to the next, "
                 "whatever happens to its waiting line in between. The simulation can end while a floor is crowded; "
                 "no `CLEARED` event is written then.")
        calls = ("The hall calls of a crowded floor, its `UP` call and its `DOWN` call, are crowded calls. Crowded "
                 "calls are assigned before the other calls (see Dispatch policy).")
        if p["mode"] == "TICK":
            calls += (" A car that opens its door at a crowded floor gets 1 more open tick than the rules of the "
                      "other sections give it (see Cars). Whether its floor is crowded at the moment the car opens "
                      "decides.")
            extra = []
            if spec.has("doortime"):
                extra.append("With the rules of Doortime, a car opens when its door is open, at the end of its "
                             "opening ticks, and the floor must be crowded at that moment. A car that reopens (see "
                             "Doortime) does not get this tick.")
            if spec.has("fire"):
                extra.append("A parked car that gets open ticks at a CLEAR command (see Fire) gets them as a car "
                             "that opens, so it gets this tick too when its floor is crowded at that moment.")
            if extra:
                calls += " " + " ".join(extra)
        else:
            calls += " A crowded call goes to the car with the most room (see Dispatch policy)."
        return "\n\n".join([check, calls])

    def order_rules(self, spec, p):
        rules = ["The crowded calls (see Crowding) with no car are assigned before the other calls with no car; "
                 "within each of the two groups, the calls keep the order that the rules above give."]
        if p["mode"] != "ROOM":
            return rules
        fewest = ("the smallest riders count (see Cars)" if counted(spec) else "the fewest riders")
        rule = ("A crowded call does not go to the car that the dispatch policy picks: it goes to the car with "
                f"{fewest} among the cars that the policy would pick from by the rules above, and among cars equal "
                "on that, to the car whose floor is nearest to the floor of the call. The floor of a car is the floor "
                "where it is, or, while it moves, the floor that it last reached or departed from. "
                + equal_tie(spec))
        if spec.has("priority") and spec.param("priority", "pick") == "NEAREST":
            rule += (" A crowded call that is a priority call goes to the car that the rule of Priority on priority "
                     "calls gives, not by this rule.")
        if spec.has("repress") and spec.param("repress", "assign") == "NEAREST":
            rule += (" A crowded call that is a pressed call goes to the car that the rule of Repress on pressed "
                     "calls gives, not by this rule.")
        by_policy = [k for k, name, key in (("a priority call", "priority", "pick"),
                                            ("a pressed call", "repress", "assign"))
                     if spec.has(name) and spec.param(name, key) == "POLICY"]
        if by_policy:
            rule += (f" This rule also applies to a crowded call that is {and_list(by_policy, 'or')}: such a call goes "
                     f"to the car with {fewest} by this rule, not to the car that the dispatch policy picks.")
        if spec.policy == "ROUND":
            rule += " An assignment by this rule does not count as a call assigned by the policy `ROUND`."
        movers = [t for name, t in (("reassign", "Reassign"), ("callage", "Call age")) if spec.has(name)]
        if movers:
            rule += (" The new car of a crowded call that the checks of " + " or ".join(movers) + " reassign is "
                     "chosen by this rule too, among the cars that those checks allow.")
        rules.append(rule)
        return rules

    def door_rules(self, spec, p):
        if p["mode"] == "TICK":
            return ["A car that opens its door at a crowded floor gets 1 more open tick (see Crowding)."]
        return []

    def events(self, spec, p):
        return [Event("CROWDED", "floor", "The floor became crowded."),
                Event("CLEARED", "floor", "The floor is no longer crowded.")]

    def step_notes(self, spec, p):
        return {"COMMANDS": ["At the end of the step, the floors become crowded or no longer crowded (see "
                             "Crowding)."]}

    def report_lines(self, spec, p):
        return ["`CROWDING <n> <ticks>`, where n is the number of `CROWDED` events and ticks is the number of ticks "
                "at whose tally step a floor was crowded, summed over the floors, so that a tick at whose tally "
                "step two floors were crowded counts twice."]

    def shape_calls(self, gen, p, focus):
        crowd_calls(gen, focus or gen.chance(0.3), p["crowd"])
