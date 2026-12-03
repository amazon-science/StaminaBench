"""Downpeak (see engine/features/downpeak.py).

The module also holds the texts that the three idle-car features Downpeak, Homing and Spread share.
"""

from typing import List

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.express import express_letter, served
from staminabench.benchmarks.elevator_sim.features.parking import (end_moments, not_stopping_text, on_the_way,
                                                                   unless_sent)
from staminabench.benchmarks.elevator_sim.features.sleep import wake_step
from staminabench.benchmarks.elevator_sim.texts import and_list

FLOORS = ("TOP", "HIGHEST")
ARRIVALS = ("HALT", "OPEN")


def no_reason_text(floor: str) -> str:
    """What a car that was sent to `floor` does when it reaches it, when reaching it is no reason to stop."""
    return (f"Reaching {floor} is no reason to stop: the car stops there, goes on or halts by the rules of Cars, so "
            "that a car with no other stop halts there when no rule of Cars makes it stop there.")


def open_text(floor: str) -> str:
    return ("It then stops there and opens its door, as for a reason to stop of Cars: it takes its direction by the "
            "rules of Cars, which give `NONE` when it has no other stop, and the passengers who wait at "
            f"{floor} may board it by the rules of Cars.")


def end_check_text(who: str) -> str:
    return f"The simulation does not end while a car is {who} (see Ticks)."


def end_note(spec, who: str, title: str) -> str:
    return f"Besides, before tick {spec.horizon}, the simulation does not end while a car is {who} (see {title})."


def peak_names(spec) -> List[str]:
    return [name for key, name in (("uppeak", "up-peak"), ("downpeak", "down-peak")) if spec.has(key)]


def peak_rule(spec, what: str) -> str:
    """The sentence on the peak modes, which win over homing and spread, or '' when no peak feature is on."""
    names = peak_names(spec)
    if not names:
        return ""
    sees = " and ".join(f"the rules of {n[0].upper() + n[1:]}" for n in names)
    modes = " or in ".join(names)
    return (f"While the group is in {modes}, {what}. Whether the group is in {modes} is looked at after {sees} "
            "in the same tally step, which come before the rules of this section (see Ticks).")


def free_conditions(spec) -> List[str]:
    """The conditions of a car that is idle with no work, as verb phrases."""
    conditions = ["is `IDLE`", "has no stops"]
    if spec.has("nightmode"):
        conditions.append("is not resting (see Night mode)")
    return conditions


def express_top(spec) -> int:
    return max(served(spec, spec.params("express")))


def express_sentence(spec, rule: str) -> str:
    """`rule` for the express car, a sentence that starts after 'The express car (see Express) ...'."""
    if not spec.has("express"):
        return ""
    return f"The express car, car {express_letter(spec, spec.params('express'))} (see Express), {rule}"


def sleep_text(spec, can: str) -> str:
    """The sentence on sleeping cars, with `can` such as 'it can go home', or '' when sleep is off."""
    if not spec.has("sleep"):
        return ""
    return (f"A sleeping car is `IDLE`, so {can}; the floor that it goes to is then one of its stops, so it begins "
            f"to wake {wake_step(spec)} (see Sleep).")


def car_rules_texts(spec, can: str, state: str, sent: str, floor: str) -> List[str]:
    """The sentences on the features of cars that meet a sending rule: `can` such as 'it can go home', `state` such
    as 'homing', `sent` such as 'goes home' and `floor` such as 'the floor it is homing to'."""
    texts = [sleep_text(spec, can)]
    if spec.has("fire"):
        texts.append(f"During fire service, every car under recall has the recall floor as one of its stops (see "
                     f"Fire), so no car under recall {sent}. A car that is {state} when fire service begins stays "
                     f"{state} by the rules of this section, so that it is no longer {state} when it reaches {floor} "
                     "on its way to the recall floor.")
    if spec.has("energy"):
        texts.append(f"The rule of Energy on idle cars that would depart applies to a car that is {state} as to "
                     f"any other car: while it keeps the car from departing, the car stays {state} (see Energy).")
    return [t for t in texts if t]


def peak_sent_text(spec) -> str:
    """The noun phrase of the cars that the peak modes send, for the features after them."""
    kinds = []
    if spec.has("uppeak"):
        kinds.append("sent to the lobby for up-peak")
    if spec.has("downpeak"):
        kinds.append("sent for down-peak")
    return "a car that is " + " or ".join(kinds)


class DownpeakDef(FeatureDef):
    NAME = "downpeak"
    TITLE = "Down-peak"
    ADDED = "When many down calls are on above the lobby, the group now enters down-peak and sends its idle cars up"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"on": rnd.choice((2, 3)), "floor": rnd.choice(FLOORS), "arrive": rnd.choice(ARRIVALS)}

    def param_changes(self, spec, p, rnd):
        floor = ("In down-peak, idle cars are now sent to the highest floor whose down call is on, instead of the "
                 "top floor" if p["floor"] == "TOP" else
                 "In down-peak, idle cars are now sent to the top floor, instead of the highest floor whose down call "
                 "is on")
        arrive = ("A car sent for down-peak now stops and opens its door at the floor it is sent to, instead of "
                  "halting there" if p["arrive"] == "HALT" else
                  "A car sent for down-peak now halts at the floor it is sent to, instead of opening its door there")
        on = 3 if p["on"] == 2 else 2
        return [ParamChange("floor", "HIGHEST" if p["floor"] == "TOP" else "TOP", floor),
                ParamChange("arrive", "OPEN" if p["arrive"] == "HALT" else "HALT", arrive),
                ParamChange("on", on, f"The group now enters down-peak when at least {on} down calls are on, "
                                      f"instead of {p['on']}")]

    def floor_text(self, spec, p) -> str:
        if p["floor"] == "TOP":
            text = f"The down-peak floor of a car is the top floor, floor {spec.top()}."
            if spec.has("express") and express_top(spec) != spec.top():
                text += " " + express_sentence(spec, f"does not serve the top floor: its down-peak floor is the "
                                                     f"highest floor that it serves, floor {express_top(spec)}.")
            return text
        text = ("The down-peak floor of a car is the highest floor whose down call is on, at the moment when the "
                "rules above come to the car.")
        if spec.has("express"):
            text += " " + express_sentence(spec, "has as its down-peak floor the highest floor that it serves whose "
                                                 "down call is on; when the down call of no floor that it serves is "
                                                 "on, it has no down-peak floor and is not sent.")
        return text

    def section(self, spec, p):
        head = ("The group of cars is in down-peak or not; it is not in down-peak at tick 0. The down calls are the "
                f"hall calls in the direction `DOWN` of the floors above the lobby, floors 1 to {spec.top()}.")
        up = " and not in up-peak" if spec.has("uppeak") else ""
        tally = ("In the tally step (see Ticks), these rules apply one after another. First, when the group is not "
                 f"in down-peak and at least {p['on']} down calls are on, the group enters down-peak: the simulator "
                 "writes `DOWNPEAK ON`; when the group is in down-peak and no down call is on, it leaves down-peak: "
                 "the simulator writes `DOWNPEAK OFF`, and every car that is sent for down-peak is no longer sent. "
                 f"Then, when the group is in down-peak{up}, each car in car order that "
                 f"{and_list(free_conditions(spec) + ['has a down-peak floor other than its floor'])} is sent for "
                 "down-peak to its down-peak floor (see below): the simulator writes `UPPER <car> <floor>`, with "
                 "that floor. Then, when the group is in down-peak, it counts one more tick of down-peak.")
        fixed = (" The floor that a car is sent to does not change while it is sent there, even when its down-peak "
                 "floor changes." if p["floor"] == "HIGHEST" else "")
        sent = ("While a car is sent for down-peak, the floor that it is sent to is one of its stops (see Cars)."
                + fixed + " So the departure step sends it toward that floor by the rules of that step"
                f"{on_the_way(spec)}. A car is no longer sent for down-peak, without an event, at the first of these "
                f"moments: {end_moments(spec, 'it reaches the floor it is sent to', ['the group leaves down-peak'])}.")
        arrival = ("When a car that is sent for down-peak reaches the floor it is sent to in the motion step, it is "
                   "no longer sent from that moment, before the rules of Cars decide whether it stops at that floor. "
                   + (open_text("that floor") if p["arrive"] == "OPEN" else no_reason_text("that floor")))
        if p["arrive"] == "OPEN" and not_stopping_text(spec, "that floor", "sent for down-peak", True):
            arrival += " " + not_stopping_text(spec, "that floor", "sent for down-peak", True)
        parts = [head, tally, self.floor_text(spec, p), sent, arrival]
        meetings = []
        if spec.has("uppeak"):
            meetings.append(
                "Up-peak wins over down-peak: while the group is in up-peak (see Up-peak), no car is sent for "
                "down-peak. The rules of Up-peak in the tally step come before those of this section (see Ticks), so "
                "whether the group is in up-peak is looked at after them: a car can be sent for down-peak in the "
                "tally step in which the group leaves up-peak, but not in the one in which it enters up-peak. The "
                "group enters and leaves down-peak by the rules above whether it is in up-peak or not, and it counts "
                "its ticks of down-peak also during up-peak. A car that is sent to the lobby for up-peak has a stop, "
                "so it is not sent for down-peak.")
        if spec.has("parking"):
            meetings.append(
                "In the tally step, the cars park before the rules of this section (see Ticks): a parking car has a "
                "stop, so it is not sent for down-peak, and a car that is sent for down-peak has a stop, so it does "
                "not park (see Parking). A car at its parking floor can be sent for down-peak.")
        if spec.has("nightmode"):
            meetings.append(
                "In the tally step, a night begins or ends and idle cars go to rest before the rules of this section "
                "(see Ticks). So during a night, the duty car is the only car that can be sent for down-peak, as "
                "every other car that is `IDLE` with no stops is resting by then, and a car that stops resting at a "
                "`DAY` can be sent in that same tally step. A car that is sent for down-peak has a stop, so it does "
                "not go to rest.")
        meetings += car_rules_texts(spec, "it can be sent for down-peak", "sent for down-peak", "is sent for down-peak",
                                    "the floor it is sent to")
        if meetings:
            parts.append(" ".join(meetings))
        return "\n\n".join(parts)

    def events(self, spec, p):
        return [Event("DOWNPEAK", "mode", "The group entered down-peak (`ON`) or left it (`OFF`)."),
                Event("UPPER", "car, floor", "The car was sent to the floor for down-peak.")]

    def stops_text(self, spec, p):
        return ["the floor that it is sent to while it is sent for down-peak (see Down-peak)"]

    def stop_rules(self, spec, p):
        if p["arrive"] == "OPEN":
            return ["A car that reaches the floor that it is sent to for down-peak also stops there and opens its "
                    f"door (see Down-peak){unless_sent(spec)}."]
        return []

    def step_notes(self, spec, p):
        return {"TALLY": ["Then the group enters or leaves down-peak, and idle cars are sent for down-peak (see "
                          "Down-peak)."]}

    def report_lines(self, spec, p):
        return ["`DOWNPEAKS <n> <ticks> <sent>`, where n is the number of `DOWNPEAK ON` events, ticks is the number "
                "of ticks of down-peak that the group counted and sent is the number of `UPPER` events (see "
                "Down-peak)."]

    def shape_calls(self, gen, p, focus):
        if not focus:
            return
        top = gen.spec.top()
        for k, call in enumerate(gen.calls):
            if gen.chance(0.6):  # down trips from the floors above the lobby, often to the lobby
                call.origin = gen.rnd.randint(1, top)
                call.dest = 0 if gen.chance(0.6) else gen.rnd.randint(0, call.origin - 1)
            if k and gen.chance(0.4):
                call.tick = gen.calls[k - 1].tick
