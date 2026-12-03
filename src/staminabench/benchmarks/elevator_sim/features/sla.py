"""SLA (see engine/features/sla.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange

TARGETS = ("FIXED", "TRIP")
REPEATS = ("ONCE", "EVERY")


def target_summary(target: str) -> str:
    return {"FIXED": "that is the same for every wait",
            "TRIP": "that grows with the distance of the trip that the passenger waits for"}[target]


def repeat_summary(repeat: str) -> str:
    return {"ONCE": "once per wait, when its SLA count reaches the SLA limit",
            "EVERY": "each time its SLA count reaches a multiple of the SLA limit"}[repeat]


class SlaDef(FeatureDef):
    NAME = "sla"
    TITLE = "SLA"
    ADDED = ("Passengers who wait too long are now late, with the new event LATE, and the report counts the "
             "boardings on time and late")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"limit": rnd.randint(3, 6), "target": rnd.choice(TARGETS), "repeat": rnd.choice(REPEATS)}

    def param_changes(self, spec, p, rnd):
        target = "TRIP" if p["target"] == "FIXED" else "FIXED"
        repeat = "EVERY" if p["repeat"] == "ONCE" else "ONCE"
        limit = rnd.choice([v for v in range(3, 7) if v != p["limit"]])
        return [
            ParamChange("target", target, f"Each wait now has an SLA limit {target_summary(target)}, instead of one "
                                          f"{target_summary(p['target'])}"),
            ParamChange("repeat", repeat, f"A waiting passenger is now late {repeat_summary(repeat)}, instead of "
                                          f"{repeat_summary(p['repeat'])}"),
            ParamChange("limit", limit, f"The SLA limit of every wait is now {limit} ticks instead of {p['limit']}"
                        if p["target"] == "FIXED" else
                        f"The SLA limit of a wait is now {limit} + d ticks instead of {p['limit']} + d, where d is the "
                        "distance of its trip"),
        ]

    def section(self, spec, p):
        limit = p["limit"]
        again = []
        if spec.has("service") and spec.param("service", "mode") == "NOW":
            again.append("a rider who alights before its destination and waits again (see Service)")
        if spec.has("errands"):
            again.append("a passenger who comes back from its errand (see Errands)")
        such = (", such as " + " or ".join(again) + "," if again else "")
        if p["target"] == "FIXED":
            target = f"The SLA limit of every wait is {limit} ticks."
        else:
            has = ("right after that event, once the rules of Transfers have acted on it, so that d is the distance "
                   "to the sky lobby when the sky lobby becomes the destination of the passenger right after that "
                   "event" if spec.has("transfers") else "at that event")
            target = (f"The SLA limit of a wait is {limit} + d ticks, where d is the distance between the floor of "
                      f"its `CALL` event and the destination that the passenger has {has}. The limit of a wait "
                      "does not change during the wait.")
        waits = ("Each `CALL` event begins a wait of its passenger, at the floor of the event, which ends when the "
                 f"passenger leaves the waiting line of that floor, whatever the reason. A passenger who begins to "
                 f"wait more than once{such} has one wait each time, each with its own SLA count and SLA limit. "
                 f"{target} The SLA count of a wait is 0 at its `CALL` event.")
        if spec.has("redirect"):
            waits += (" A waiting passenger who keeps its place in the waiting line after a GOTO command stays in the "
                      "same wait, with its SLA count and its SLA limit, also when its destination changes; one who "
                      "begins to wait again begins a new wait (see Redirect).")
        if p["repeat"] == "ONCE":
            reach = "is now the SLA limit of its wait"
            once = " So a passenger is late at most once in each wait."
        else:
            reach = ("is now a multiple of the SLA limit of its wait, that is the limit, twice the limit, three times "
                     "the limit and so on,")
            once = ""
        before = []
        if spec.has("patience"):
            before.append("gives up (see Patience)")
        if spec.has("stairs"):
            before.append("takes the stairs (see Stairs)")
        late = ("In the tally step, right after the rules of that step that the Ticks section gives before this one, "
                f"the SLA count of every waiting passenger grows by 1. Then every waiting passenger whose SLA count "
                f"{reach} is late: the simulator writes `LATE <passenger> <floor>`, with the floor where it waits, "
                "for each of them one after another in the order of their waiting numbers, the smallest first."
                f"{once} Being late changes nothing else: the passenger stays in the waiting line.")
        if before:
            late += (" A passenger who " + " or ".join(before) + " in a tally step has left the waiting line before "
                     "the SLA counts grow in that step.")
        boards = ("A wait is late when the passenger was late at least once in it. Each `BOARD` event ends a wait: "
                  "it is a boarding on time when that wait was not late, and a boarding late when it was. A wait that "
                  "ends in another way, or that has not ended when the simulation ends, is neither.")
        return "\n\n".join([waits, late, boards])

    def events(self, spec, p):
        return [Event("LATE", "passenger, floor", "The waiting passenger is late at the floor (see SLA).")]

    def step_notes(self, spec, p):
        return {"TALLY": ["Then the SLA counts of the waiting passengers grow, and passengers become late (see "
                          "SLA)."]}

    def passenger_fields(self, spec, p):
        return ["`<lates>` is the number of `LATE` events of the passenger"]

    def report_lines(self, spec, p):
        return ["`SLA <late> <ontime> <boardedlate>`, where late is the number of `LATE` events, ontime is the number "
                "of boardings on time and boardedlate the number of boardings late (see SLA)."]
