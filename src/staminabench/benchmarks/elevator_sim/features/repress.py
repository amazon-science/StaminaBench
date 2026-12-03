"""Repress (see engine/features/repress.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list, later_groups

ASSIGNS = ("POLICY", "NEAREST")
REPEATS = ("ONCE", "EVERY")


def tie_text(spec) -> str:
    if spec.ties == "ORDER":
        return "among equally near cars, the first in car order"
    return ("among equally near cars, an idle car before a car that is not idle, and among cars that are both idle or "
            "both not idle, the first in car order")


def nearest_meetings(spec) -> str:
    """With assign NEAREST: the preferences of the rules below that do not apply to a pressed call, which goes to the
    nearest of all the cars that can take it (the engine narrows the cars to that one before them)."""
    prefs = []
    if spec.has("zones") and spec.param("zones", "mode") == "PREFER":
        prefs.append("the preference of Zones")
    if spec.has("sleep") and spec.param("sleep", "calls") == "AVOID":
        prefs.append("the preference of Sleep for awake cars")
    if spec.has("priority") and spec.param("priority", "others") == "LAST":
        prefs.append("the preference of Priority for cars that have no priority call")
    if spec.has("callage"):
        prefs.append("the preference of Call age for idle cars")
    kinds = [k for k, name in (("a priority call", "priority"), ("an urgent call", "callage")) if spec.has(name)]
    text = ""
    if prefs:
        text += (" The rules below by which the policy picks among only some of the cars that can take a call, "
                 f"{and_list(prefs)}, do not apply to a pressed call.")
    if kinds:
        text += f" A pressed call goes to this car also when it is {and_list(kinds, 'or')}."
    return text


def own_rules(spec, call: str) -> str:
    """For a `call` (a pressed call or a priority call) that goes to the car that the dispatch policy picks: the rules
    of Priority, Repress and Crowding that give the car of some calls instead of the policy (the engine's
    `candidates` of Repress and `pick_instead` of Priority and Crowding), when they can apply to such a call."""
    rules = []
    if call != "priority call" and spec.has("priority") and spec.param("priority", "pick") == "NEAREST":
        rules.append(f"a {call} that is a priority call goes to the nearest car by the rule of Priority on priority "
                     "calls")
    if call != "pressed call" and spec.has("repress") and spec.param("repress", "assign") == "NEAREST":
        rules.append(f"a {call} that is a pressed call goes to the nearest car by the rule of Repress on pressed "
                     "calls")
    if spec.has("crowding") and spec.param("crowding", "mode") == "ROOM":
        rules.append(f"a {call} that is a crowded call goes to the car that the rule of Crowding on crowded calls "
                     "gives (see below)")
    if not rules:
        return ""
    return f" But {and_list(rules)}, as any other call of that kind."


class RepressDef(FeatureDef):
    NAME = "repress"
    TITLE = "Repress"
    ADDED = "A passenger who has waited long now presses the button again, and its hall call is assigned again"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"after": rnd.randint(4, 8), "assign": rnd.choice(ASSIGNS), "repeat": rnd.choice(REPEATS)}

    def param_changes(self, spec, p, rnd):
        if p["assign"] == "POLICY":
            assign = ParamChange("assign", "NEAREST", "A hall call that a passenger pressed again now goes to the "
                                                      "nearest car, whatever the dispatch policy")
        else:
            assign = ParamChange("assign", "POLICY", "A hall call that a passenger pressed again now goes to the car "
                                                     "that the dispatch policy picks")
        if p["repeat"] == "ONCE":
            repeat = ParamChange("repeat", "EVERY", f"A waiting passenger now presses the button again every "
                                                    f"{p['after']} ticks of its wait, not only once")
        else:
            repeat = ParamChange("repeat", "ONCE", "A waiting passenger now presses the button again only once each "
                                                   "time it waits at a floor")
        after = rnd.choice([v for v in range(4, 9) if v != p["after"]])
        return [assign, repeat,
                ParamChange("after", after, f"A waiting passenger now presses the button again when its press count "
                                            f"reaches {after} instead of {p['after']}")]

    def section(self, spec, p):
        a = p["after"]
        if p["repeat"] == "ONCE":
            when = (f"is {a} presses the button again. A passenger presses again at most once each time it waits at a "
                    "floor.")
        else:
            when = f"is a multiple of {a}, that is {a}, {2 * a}, {3 * a} and so on, presses the button again."
        return ("A waiting passenger has a press count, which is 0 each time it begins to wait at a floor. In the tally "
                "step, after the rules of that step that come before this one (see Ticks), the press count of every "
                "waiting passenger grows by 1. Then every waiting passenger whose press count " + when + " The "
                "passengers who press again do so one after another, in the order of their waiting numbers, the "
                "smallest first: for each, the simulator writes `REPRESS <passenger> <floor>`, with the floor where it "
                "waits, and when its hall call, the call of its floor in its direction, is assigned to a car, the call "
                "loses its car.\n\n"
                "A hall call for which a passenger pressed again is a pressed call until the end of the next "
                "assignment step, whether it had a car or not. The Dispatch policy section says in what order that "
                "step takes the pressed calls and how it assigns them.")

    def order_rules(self, spec, p):
        rules = ["The pressed calls (see Repress) with no car are assigned before the other calls with no car; within "
                 "each of the two groups, the calls keep the order that the rules above give."
                 + later_groups(spec, "repress")]
        if p["assign"] == "POLICY":
            rules.append("A pressed call goes to the car that the dispatch policy picks, like any other call."
                         + own_rules(spec, "pressed call"))
        else:
            floor = ("" if spec.policy in ("NEAREST", "LEAST") else
                     " The floor of a car is the floor where it is, or, while it moves, the floor that it last reached "
                     "or departed from.")
            rule = ("Whatever the dispatch policy, a pressed call goes to the car whose floor is nearest to the floor "
                    f"of the call, among all the cars that can take it, and {tie_text(spec)}.{floor}")
            rule += nearest_meetings(spec)
            if spec.policy == "ROUND":
                rule += (" Such an assignment counts as one by the policy `ROUND`: the next call that the policy "
                         "assigns goes to the first car that can take it after the car of the pressed call.")
                if spec.has("priority") and spec.param("priority", "pick") == "NEAREST":
                    rule += (" A pressed call that is a priority call is the exception: it goes to the same car by the "
                             "rule of Priority on priority calls, and that assignment does not count as one by the "
                             "policy `ROUND`.")
            rules.append(rule)
        return [" ".join(rules)]

    def events(self, spec, p):
        return [Event("REPRESS", "passenger, floor", "The waiting passenger pressed the button of its hall call at "
                                                     "the floor again.")]

    def step_notes(self, spec, p):
        return {"TALLY": ["Then waiting passengers who have waited long press the button again (see Repress)."]}

    def passenger_fields(self, spec, p):
        return ["`<presses>` is the number of its `REPRESS` events"]
