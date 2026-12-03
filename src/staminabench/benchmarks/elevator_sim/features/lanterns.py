"""Lanterns (see engine/features/lanterns.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list

LANTERNS = ("DOORS", "OPEN")
CHIMES = ("CALL", "AHEAD")


def lantern_summary(lantern: str) -> str:
    return {"DOORS": "only when an open car takes a direction in the doors step",
            "OPEN": "also each time a car opens its door with a direction"}[lantern]


class LanternsDef(FeatureDef):
    NAME = "lanterns"
    TITLE = "Lanterns"
    ADDED = ("Cars now light their hall lanterns and ring their chimes, with the new events LANTERN and CHIME, and "
             "the report counts them per car")

    def sample_params(self, spec, rnd):
        return {"lantern": rnd.choice(LANTERNS), "chime": rnd.choice(CHIMES)}

    def param_changes(self, spec, p, rnd):
        lantern = "OPEN" if p["lantern"] == "DOORS" else "DOORS"
        chime = "AHEAD" if p["chime"] == "CALL" else "CALL"
        chime_text = ("only when the hall call of that floor in the direction it took as it opened is one of its "
                      "calls, instead of when any of its calls is of that floor" if chime == "AHEAD" else
                      "when any of its calls is of that floor, in either direction, instead of only when its call of "
                      "that floor is in the direction it took as it opened")
        return [
            ParamChange("lantern", lantern, f"A car now writes `LANTERN` {lantern_summary(lantern)}, instead of "
                                            f"{lantern_summary(p['lantern'])}"),
            ParamChange("chime", chime, f"A car that opens its door now writes `CHIME` {chime_text}"),
        ]

    def section(self, spec, p):
        doors = ("In the doors step, when the turn of an `OPEN` car comes and its direction is `NONE`, the car takes "
                 "the direction of the first passenger of the waiting line who may board it, when there is one (see "
                 "Cars). Right after it takes that direction, before any passenger boards it in that step, the "
                 "simulator writes `LANTERN <car> <floor> <direction>`, with its floor and the direction that it "
                 "took, also when no passenger then boards it. A car whose direction is not `NONE` when its turn "
                 "comes, and a car that takes no direction because no passenger who may board it waits at its floor, "
                 "write no `LANTERN` in the doors step.")
        notes = []
        if spec.has("doortime"):
            notes.append("Only a car that is `OPEN` when its turn comes takes a direction in this way: an `OPENING` "
                         "car, a `CLOSING` car and a car whose door opens in that doors step take none in that step "
                         "(see Doortime).")
        if spec.has("nudging"):
            notes.append("A car that nudges in a doors step takes no direction in that step (see Nudging).")
        if notes:
            doors += " " + " ".join(notes)
        if p["chime"] == "CALL":
            chime = "at least one of its calls is a hall call of that floor, in either direction"
            never = ""
        else:
            chime = "the hall call of that floor in the direction that the car took as it opened is one of its calls"
            never = " A car that opens with the direction `NONE` never chimes."
        opening = (f"When a car opens its door (see Cars), the simulator writes `CHIME <car> <floor>`, with its floor, "
                   f"when, by the calls of the car at that moment, {chime}.{never}")
        if p["lantern"] == "OPEN":
            opening += (" Then, when the direction that the car took as it opened is not `NONE`, the simulator writes "
                        "`LANTERN <car> <floor> <direction>`, with its floor and that direction.")
        after = []
        if spec.has("errands"):
            after.append("the `ERRAND` events of Errands")
        if spec.has("fire"):
            after.append("the `RECALL` events of Fire")
        such = f", such as {and_list(after)}" if after else ""
        opening += (" These events of a car come after every other event of its opening: after its `OPEN` event, the "
                    "`ALIGHT` events of its riders, and every event that the rules of the other sections write as the "
                    f"car opens, also those that follow an `ALIGHT` event{such}. A car writes them only with an `OPEN` "
                    "event")
        if spec.has("doortime"):
            opening += (": a car whose door begins to open writes them when its door is open, with its `OPEN` event, "
                        "and a car that reopens (see Doortime) writes none.")
        else:
            opening += "."
        return "\n\n".join([doors, opening])

    def events(self, spec, p):
        return [Event("LANTERN", "car, floor, direction", "The car lit its hall lantern at the floor for the "
                                                          "direction (see Lanterns)."),
                Event("CHIME", "car, floor", "The car rang its chime at the floor, where it opened for one of its "
                                             "calls (see Lanterns).")]

    def report_lines(self, spec, p):
        return ["A line per car, in car order: `LANTERNS <car> <up> <down> <chimes>`, where up and down are the "
                "numbers of the `LANTERN` events of the car with the direction `UP` and with the direction `DOWN`, "
                "and chimes is the number of its `CHIME` events."]
