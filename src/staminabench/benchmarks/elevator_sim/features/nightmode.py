"""Nightmode (see engine/features/nightmode.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list, still_lost

DUTIES = ("A", "LOBBY")
CALLS = ("KEEP", "MOVE")


def duty_text(p) -> str:
    if p["duty"] == "A":
        return "car A is the duty car of the night"
    return ("the duty car of the night is the car whose floor is nearest to the lobby at that moment, that is the "
            "car with the smallest floor, and among cars at the same floor the first in car order; the floor of a "
            "moving car is the floor that it last reached or departed from")


def leaving_text(spec) -> str:
    """The rules of other sections by which a resting car with no call has a stop or opens its door, or '' (in the
    engine, a resting car takes the departure step as any idle car: the hooks `targets` of Fire and Maintenance and
    `depart_instead` of Fire, Independent and Maintenance)."""
    rules = []
    if spec.has("fire"):
        rules.append("a resting car under recall has the recall floor as one of its stops (see Fire)")
    if spec.has("maintenance"):
        rules.append("a resting car that is due for maintenance has the lobby as one of its stops (see Maintenance)"
                     if spec.param("maintenance", "where") == "LOBBY" else
                     "a resting car that is due for maintenance goes into maintenance at its floor (see Maintenance)")
    if spec.has("independent"):
        rules.append("a resting independent car opens its door at its floor (see Independent service)")
    if not rules:
        return ""
    return (f", except by these rules of other sections: {and_list(rules)}. Such a car takes the departure step as "
            "any other idle car (see Ticks), and it stops resting, without an event, once it is no longer `IDLE`")


class NightmodeDef(FeatureDef):
    NAME = "nightmode"
    TITLE = "Night mode"
    ADDED = ("When no CALL command has come for some ticks, the group now enters night mode, in which the hall calls "
             "go to one duty car")
    RESTRICTS_CARS = True
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"quiet": rnd.randint(8, 15), "duty": rnd.choice(DUTIES), "calls": rnd.choice(CALLS)}

    def param_changes(self, spec, p, rnd):
        duty = ("The duty car of a night is now the car nearest to the lobby, instead of car A" if p["duty"] == "A"
                else "The duty car of a night is now car A, instead of the car nearest to the lobby")
        calls = ("When a night begins, each call of a car other than the duty car now loses its car"
                 if p["calls"] == "KEEP" else
                 "When a night begins, the cars other than the duty car now keep their calls")
        quiet = rnd.choice([v for v in range(8, 16) if v != p["quiet"]])
        return [ParamChange("duty", "LOBBY" if p["duty"] == "A" else "A", duty),
                ParamChange("calls", "MOVE" if p["calls"] == "KEEP" else "KEEP", calls),
                ParamChange("quiet", quiet, f"A night now begins when no CALL command has taken effect for {quiet} "
                                            f"ticks, instead of {p['quiet']}")]

    def section(self, spec, p):
        move = " Each call of a car other than the duty car loses its car." if p["calls"] == "MOVE" else ""
        tally = "\n".join([
            "The group is in night mode or not; it is not in night mode at tick 0. During a night, one car is the "
            "duty car of the night: it is chosen when the night begins and stays the duty car until the night ends, "
            "whatever its state.",
            "",
            "In the tally step of tick t (see Ticks), let c be the tick of the last CALL command that has taken "
            "effect so far, or 0 when none has; c is t when a CALL command took effect in the commands step of tick "
            "t. These rules apply one after another:",
            "",
            "- When the group is in night mode and c is t, the night ends: the simulator writes `DAY`, the group is "
            "no longer in night mode, and every resting car stops resting.",
            f"- When the group is not in night mode and t − c is {p['quiet']} or more, a night begins: the group is "
            f"in night mode, and {duty_text(p)}.{move}",
            "- Then, when the group is in night mode, each car in car order, other than the duty car, that is "
            "`IDLE`, has no stops and is not resting goes to rest at its floor: the simulator writes `NIGHT <car>`, "
            "and the car is resting.",
            "- Then every resting car counts one more tick of rest.",
        ])
        if p["calls"] == "KEEP":
            calls = ("The other cars keep the calls that they had when the night began and serve them by the rules of "
                     "Cars." + still_lost(spec, ("keep", "express", "fussy", "bypass", "reassign", "callage", "repress"),
                                          "These calls"))
        else:
            calls = ("The calls that lost their car when the night began are assigned again by the rules of Dispatch "
                     "policy, so to the duty car when it can take them. A car that lost its calls in this way goes "
                     "on by the rules of Cars: a moving car with no other stop halts at the next floor it reaches.")
        service = (", such as `OUT` when a SERVICE command takes it out of service," if spec.has("service") else "")
        rules = " ".join([
            "While the group is in night mode, a car other than the duty car can take a hall call in the assignment "
            "step only when the duty car cannot take it by the other rules on which cars can take a call (see "
            "Dispatch policy). So a call that a CALL command puts on at tick t goes to the duty car in the "
            "assignment step of tick t when the duty car can take it, before the night ends in the tally step. "
            "This rule only narrows the cars that the dispatch policy picks from: a call that goes to the duty car "
            "in this way is still assigned by the policy"
            + (", and it counts as the previous call assigned by the policy `ROUND`." if spec.policy == "ROUND"
               else "."),
            calls,
            "Resting is not a car state: a resting car is `IDLE`, and the rules of the other sections on `IDLE` "
            "cars apply to it. A resting car to which a call is assigned stops resting, without an event; while it "
            f"has no call, it has no stops and stays at its floor{leaving_text(spec)}. A car is resting only "
            f"while it is `IDLE`: a resting car that enters another state{service} stops resting, without an "
            "event, and when it is `IDLE` again during the night, it can go to rest again."])
        parts = [tally, rules]
        if spec.has("parking"):
            parts.append("A resting car does not park: its parking count grows by the rules of Parking, but it does "
                         "not park while it is resting. In the tally step, the cars park before the night ends "
                         "(see Ticks), so that a car that stops resting at a `DAY` parks in the tally step of the "
                         "next tick at the earliest.")
        if spec.has("uppeak"):
            parts.append("A resting car is not sent to the lobby in up-peak (see Up-peak), and the group enters and "
                         "leaves up-peak by the same rules during a night. In the tally step, cars are sent to the "
                         "lobby before they go to rest (see Ticks), so that a car sent to the lobby has a stop and "
                         "does not go to rest.")
        if spec.has("sleep"):
            sleeping = ("Resting does not change the rules of Sleep: a resting car counts its sleep count, falls "
                        "asleep and wakes by those rules, and it stays sleeping or waking when the night ends.")
            if spec.param("sleep", "calls") == "AVOID":
                sleeping += (" The rule of Sleep on awake cars picks among the cars that can take a call by the "
                             "rules of this section: during a night, a sleeping duty car that can take a call gets "
                             "it, and when the duty car cannot take it, the policy prefers the awake cars among the "
                             "others.")
            parts.append(sleeping)
        return "\n\n".join(parts)

    def events(self, spec, p):
        return [Event("NIGHT", "car", "The car went to rest for the night at its floor."),
                Event("DAY", "none", "The night ended.")]

    def order_rules(self, spec, p):
        return ["While the group is in night mode, a car other than the duty car of the night can take a call only "
                "when the duty car cannot take it (see Night mode)."]

    def step_notes(self, spec, p):
        return {"TALLY": ["Then a night begins or ends, and idle cars go to rest (see Night mode)."]}

    def car_fields(self, spec, p):
        return ["`<rested>` is the number of ticks of rest that the car counted (see Night mode)"]

    def shape_calls(self, gen, p, focus):
        if not focus or len(gen.calls) < 2:
            return
        gap = p["quiet"] + gen.rnd.randint(0, 8)
        for call in gen.calls[gen.rnd.randint(1, len(gen.calls) - 1):]:
            call.tick += gap
