"""Sleep (see engine/features/sleep.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.parking import spread_calls
from staminabench.benchmarks.elevator_sim.texts import and_list, ticks_text

CALLS = ("AVOID", "ANY")


def out_text(spec) -> str:
    if spec.has("service"):
        return ", such as `OUT` when a SERVICE command takes it out of service,"
    return ""


def taken_text(spec) -> str:
    """The rules of the departure step before those of Sleep that take a sleeping car, so that it takes none of the
    rules of Sleep in that step, or '' (in the engine, the hooks `depart_instead` of Fire, Independent, Maintenance,
    Earthquake and Energy run before Sleep's)."""
    leaves = []
    if spec.has("fire"):
        leaves.append("a sleeping car under recall departs toward the recall floor, or opens its door when its floor "
                      "is the recall floor (see Fire)")
    if spec.has("independent"):
        leaves.append("a sleeping independent car opens its door at its floor (see Independent service)")
    if spec.has("maintenance"):
        leaves.append("a sleeping car that is due for maintenance goes into maintenance when the rule of that step on "
                      "due cars applies to it (see Maintenance)")
    texts = []
    if leaves:
        texts.append(f"So {and_list(leaves)}, at once, without waking first: it is then no longer `IDLE`, so it is "
                     "awake from then on, without a `WAKE` event.")
    if spec.has("earthquake"):
        who = "any other sleeping car" if leaves else "a sleeping car"
        texts.append(f"While a quake lasts, {who} does nothing in the departure step (see Earthquake), so that it "
                     "neither begins to wake nor wakes.")
    if not texts:
        return ""
    if spec.has("energy"):
        texts.append("A sleeping car that the rule of `ECO` holds writes `ECO` and does nothing else in that step "
                     "(see Ticks).")
    return " ".join(["The rules of the departure step that come before those of Sleep (see Ticks) apply to a sleeping "
                     "car as to any other car, and in a departure step in which one of them applies to it, a sleeping "
                     "car takes none of the three rules above."] + texts)


def late_wake_text(spec) -> str:
    """When a waking car wakes whose ready tick comes while a rule of the departure step before those of Sleep keeps
    it `IDLE` and from taking the rules of Sleep, or ''."""
    holds = (["the rule of `ECO` holds it"] if spec.has("energy") else []) + (
        ["a quake lasts"] if spec.has("earthquake") else [])
    nots = (["that rule does not hold it"] if spec.has("energy") else []) + (
        ["no quake lasts"] if spec.has("earthquake") else [])
    if not holds:
        return ""
    return (f" A waking car whose ready tick comes while {and_list(holds, 'or')} wakes in the first later departure "
            f"step in which {and_list(nots)} (see Ticks).")


def wake_step(spec) -> str:
    """When a sleeping car that gets a stop in a tally step (it parks, is sent or goes home) begins to wake, after
    'it begins to wake '. In the engine, the hooks `depart_instead` of Fire, Independent, Maintenance, Earthquake and
    Energy run before Sleep's: they take the car (it is then awake, without `WAKE`) or hold it (it does not begin to
    wake in that step)."""
    if any(spec.has(name) for name in ("fire", "independent", "maintenance", "earthquake", "energy")):
        return ("in the next departure step in which none of the rules of that step before those of Sleep applies "
                "to it, when it is still sleeping and has a stop then")
    return "in the next departure step"


def zones_prefer(spec) -> bool:
    return spec.has("zones") and spec.param("zones", "mode") == "PREFER"


def repress_nearest(spec) -> bool:
    return spec.has("repress") and spec.param("repress", "assign") == "NEAREST"


def avoid_text(spec) -> str:
    """The awake preference of the assignment step (mode AVOID), with its order against the rules of other
    features that narrow the cars among which the policy picks."""
    text = ("In the assignment step, this rule narrows the cars among which the dispatch policy picks the car of a "
            "hall call: when at least one of them is awake, the policy picks among the awake ones only, as if they "
            "were the only cars that can take the call; otherwise it picks among all of them.")
    if zones_prefer(spec):
        text += (" The preference of Zones for the cars whose zone holds the floor of the call (see Zones) comes "
                 "first: the awake preference picks among the cars that the rule of Zones leaves, so that a "
                 "sleeping car whose zone holds the floor of the call gets the call before an awake car whose zone "
                 "does not hold it, when no awake car whose zone holds that floor can take the call.")
    if repress_nearest(spec):
        text += (" A pressed call that goes to the nearest car by the rule of Repress goes to that car, sleeping or "
                 "not: the awake preference does not apply to it (see Repress).")
    return text + (" A waking car is a sleeping car for this rule. Whether a car is awake is decided at the moment "
                   "when the call is assigned (see Dispatch policy).")


class SleepDef(FeatureDef):
    NAME = "sleep"
    TITLE = "Sleep"
    ADDED = "Cars that stand idle with no work now fall asleep, and need some ticks to wake up"

    def sample_params(self, spec, rnd):
        return {"after": rnd.randint(3, 6), "wake": rnd.choice((1, 2)), "calls": rnd.choice(CALLS)}

    def param_changes(self, spec, p, rnd):
        calls = ("A sleeping car now takes a hall call only when no awake car can take it" if p["calls"] == "ANY"
                 else "Sleeping cars now take hall calls like awake cars")
        wake = 2 if p["wake"] == 1 else 1
        after = rnd.choice([v for v in range(3, 7) if v != p["after"]])
        return [ParamChange("calls", "AVOID" if p["calls"] == "ANY" else "ANY", calls),
                ParamChange("wake", wake, f"A sleeping car now needs {ticks_text(wake)} to wake up, instead of "
                                          f"{ticks_text(p['wake'])}"),
                ParamChange("after", after, f"A car now falls asleep when its sleep count reaches {after}, instead "
                                            f"of {p['after']}")]

    def section(self, spec, p):
        states = ("A car is awake or sleeping, and every car is awake at tick 0. Sleeping is not a car state: a "
                  "sleeping car is `IDLE`, and the rules of the other sections on `IDLE` cars apply to it, except "
                  "where this section says otherwise. A car is sleeping only while it is `IDLE`: a sleeping car "
                  f"that enters another state{out_text(spec)} is awake from then on, without a `WAKE` event, and it "
                  "is no longer waking.")
        count = ("Every car has a sleep count, which is 0 at tick 0. In the tally step (see Ticks), each car in "
                 "car order takes these two rules, one after the other. First, when the car is `IDLE`, awake and has "
                 "no stops, its sleep count grows by 1; otherwise its sleep count becomes 0. Then, when its sleep "
                 f"count is {p['after']}, the car falls asleep: the simulator writes `SLEEP <car>`, and the car is "
                 "sleeping from then on. After these rules, in the same step, every car that is sleeping counts one "
                 "more tick asleep, a car that fell asleep in this step too.")
        taken = taken_text(spec)
        who = (" to which none of the rules of that step before those of Sleep applies" if taken else
               " that the rule of `ECO` does not hold" if spec.has("energy") else "")
        wake = "\n".join([
            "A sleeping car does not take the choice of the departure step. Instead, when the departure step of "
            f"tick t comes to a sleeping car{who} (see Ticks):",
            "",
            "- when the car is waking and its ready tick is t or earlier, it wakes: the simulator writes `WAKE "
            "<car>`, the car is awake from then on, and it then takes the choice of the departure step at once, in "
            "the same step;",
            "- otherwise, when the car is not waking and it has a stop, it begins to wake: it is waking from then "
            f"on, with the ready tick t + {p['wake']}, and it does nothing else in this step;",
            "- otherwise, it does nothing in this step.",
        ])
        calls = (avoid_text(spec) if p["calls"] == "AVOID" else
                 "In the assignment step, sleeping cars take hall calls like awake cars (see Dispatch policy).")
        rest = " ".join([
            "A waking car is still sleeping until it wakes. A car begins to wake only in a departure step, by the "
            "stops it has at that moment, and it wakes at its ready tick even when it has no stop by then."
            + late_wake_text(spec), calls, "The simulation does not end while a car is waking (see Ticks)."])
        parts = [states, count, wake] + ([taken] if taken else []) + [rest]
        if spec.has("parking"):
            parts.append("A sleeping car parks by the rules of Parking, as it is `IDLE`: its parking floor is then "
                         f"one of its stops, so that it begins to wake {wake_step(spec)}. In the tally step, "
                         "the cars park before they count their sleep counts (see Ticks), so that a car that parks "
                         "in a tally step has a stop when it counts its sleep count in that step.")
        return "\n\n".join(parts)

    def events(self, spec, p):
        return [Event("SLEEP", "car", "The car fell asleep."), Event("WAKE", "car", "The car woke up.")]

    def order_rules(self, spec, p):
        if p["calls"] == "AVOID" and zones_prefer(spec):
            return ["After the preference of Zones above, when at least one of the cars that it leaves is awake, the "
                    "policy picks among the awake ones only (see Sleep)."]
        if p["calls"] == "AVOID":
            return ["When at least one of the cars that can take a call is awake, the policy picks among the awake "
                    "ones only (see Sleep)."]
        return ["A car that is sleeping (see Sleep) can take calls like any other car."]

    def departure_rules(self, spec, p):
        if spec.has("energy"):
            return ["The rule of `ECO` above applies to a sleeping car too, waking or not, before the rules of Sleep: "
                    "such a car would depart by the choice below when its direction and its stops are as that rule "
                    "says. A sleeping car that the rule of `ECO` holds writes `ECO` and does nothing else in this "
                    "step, so that it neither begins to wake nor wakes. A sleeping car that it does not hold takes "
                    "the rules of Sleep for the departure step, and when it is still sleeping after them, it does "
                    "nothing else in this step (see Sleep)."]
        return ["A car that is sleeping takes the rules of Sleep for the departure step, and when it is still "
                "sleeping after them, it does nothing else in this step (see Sleep)."]

    def step_notes(self, spec, p):
        return {"END": [f"Besides, before tick {spec.horizon}, the simulation does not end while a car is waking "
                        "(see Sleep)."],
                "TALLY": ["Then each car counts its sleep count and may fall asleep, and the sleeping cars count "
                          "their ticks asleep (see Sleep)."]}

    def car_fields(self, spec, p):
        return ["`<asleep>` is the number of ticks that the car counted asleep (see Sleep)"]

    def shape_calls(self, gen, p, focus):
        if focus:
            spread_calls(gen, p["after"] + 1, p["after"] + 6, 0.3)
