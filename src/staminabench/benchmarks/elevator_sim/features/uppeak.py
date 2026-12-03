"""Uppeak (see engine/features/uppeak.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.doortime import reopens
from staminabench.benchmarks.elevator_sim.features.parking import (arrival_text, end_moments, not_stopping_text,
                                                                   on_the_way, unless_sent)
from staminabench.benchmarks.elevator_sim.features.sleep import wake_step
from staminabench.benchmarks.elevator_sim.texts import ticks_text

MODES = ("OPEN", "HOLD")


def more_ticks(n: int) -> str:
    return "1 more open tick" if n == 1 else f"{n} more open ticks"


def hold_text(spec, p) -> str:
    text = (f"While the group is in up-peak, a car that opens its door at the lobby, for whatever reason, gets "
            f"{more_ticks(p['hold'])} than the rules of the other sections give it. Whether the group is in up-peak "
            "at the moment the car opens decides (see Cars).")
    if spec.has("doortime"):  # in the engine, Doortime.reopen gives the core's open ticks, without dwell_ticks
        text += (" With the rules of Doortime, a car opens when its door is open, at the end of its opening ticks, "
                 "and the group must be in up-peak at that moment."
                 + (" A car that reopens (see Doortime) does not open its door in this way and does not get these "
                    "ticks." if reopens(spec) else ""))
    if spec.has("fire") and spec.param("fire", "floor") == "LOBBY":  # Fire's CLEAR calls dwell_ticks
        text += (" A parked car that gets open ticks at a CLEAR command (see Fire) gets them as a car that opens, so "
                 "it gets these ticks too when the group is in up-peak at that moment.")
    return text


class UppeakDef(FeatureDef):
    NAME = "uppeak"
    TITLE = "Up-peak"
    ADDED = "When passengers crowd at the lobby, the group now enters up-peak and sends its idle cars there"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"on": rnd.randint(2, 4), "mode": rnd.choice(MODES), "hold": rnd.choice((1, 2))}

    def param_changes(self, spec, p, rnd):
        if p["mode"] == "OPEN":
            mode = (f"In up-peak, a car sent to the lobby now halts there instead of opening its door, and a car "
                    f"that opens at the lobby now keeps its door open {ticks_text(p['hold'])} longer")
        else:
            mode = ("In up-peak, a car sent to the lobby now opens its door there instead of halting, and a car that "
                    "opens at the lobby now keeps its door open for the usual open ticks")
        on = rnd.choice([v for v in range(2, 5) if v != p["on"]])
        changes = [ParamChange("mode", "HOLD" if p["mode"] == "OPEN" else "OPEN", mode),
                   ParamChange("on", on, f"The group now enters up-peak when at least {on} passengers wait at the "
                                         f"lobby, instead of {p['on']}")]
        if p["mode"] == "HOLD":
            hold = 2 if p["hold"] == 1 else 1
            changes.append(ParamChange("hold", hold, f"In up-peak, a car that opens at the lobby now gets "
                                                     f"{more_ticks(hold)}, instead of {p['hold']}"))
        return changes

    def section(self, spec, p):
        head = ("The group of cars is in up-peak or not; it is not in up-peak at tick 0. A passenger waits at the "
                "lobby while it is in the waiting line of floor 0.")
        if spec.has("groups"):
            head += (" A group (see Groups) counts as one passenger in these rules, whatever the number of its "
                     "companions.")
        tally = ("In the tally step (see Ticks), these rules apply one after another. First, when the group is not "
                 f"in up-peak and at least {p['on']} passengers wait at the lobby, the group enters up-peak: the "
                 "simulator writes `PEAK UP`; when the group is in up-peak and no passenger waits at the lobby, it "
                 "leaves up-peak: the simulator writes `PEAK OFF`, and every car that is sent to the lobby is no "
                 "longer sent there. Then, when the group is in up-peak, each car in car order that is `IDLE`, has "
                 "no stops"
                 + (", is not resting (see Night mode)" if spec.has("nightmode") else "")
                 + " and is not at the lobby is sent to the lobby: the simulator writes `LOBBY <car>`. Then, "
                 "when the group is in up-peak, it counts one more tick of up-peak.")
        sent = ("While a car is sent to the lobby, the lobby is one of its stops (see Cars). So the departure step "
                f"sends it toward the lobby by the rules of that step{on_the_way(spec)}. A car is no longer sent to "
                "the lobby, without an event, at the first of these moments: "
                f"{end_moments(spec, 'it reaches the lobby', ['the group leaves up-peak'])}.")
        arrival = ("When a car that is sent to the lobby reaches the lobby in the motion step, it is no longer sent "
                   "there from that moment, before the rules of Cars decide whether it stops at the lobby. "
                   + arrival_text(p["mode"] == "OPEN", "the lobby", "a car sent to the lobby"))
        if p["mode"] == "OPEN" and not_stopping_text(spec, "the lobby", "sent to the lobby"):
            arrival += " " + not_stopping_text(spec, "the lobby", "sent to the lobby")
        parts = [head, tally, sent, arrival]
        if p["mode"] == "HOLD":
            parts.append(hold_text(spec, p))
        meetings = []
        if spec.has("parking"):
            meetings.append("In the tally step, the cars park before the group enters or leaves up-peak (see Ticks). "
                            "A parking car has a stop, so it is not sent to the lobby, and a car sent to the lobby "
                            "has a stop, so it does not park (see Parking).")
        if spec.has("sleep"):
            meetings.append("A sleeping car is `IDLE`, so it can be sent to the lobby; the lobby is then one of its "
                            f"stops, so it begins to wake {wake_step(spec)} (see Sleep).")
        if meetings:
            parts.append(" ".join(meetings))
        return "\n\n".join(parts)

    def events(self, spec, p):
        return [Event("PEAK", "mode", "The group entered up-peak (`UP`) or left it (`OFF`)."),
                Event("LOBBY", "car", "The car was sent to the lobby for up-peak.")]

    def stops_text(self, spec, p):
        return ["the lobby while it is sent to the lobby (see Up-peak)"]

    def stop_rules(self, spec, p):
        if p["mode"] == "OPEN":
            return ["A car that reaches the lobby while it is sent there for up-peak also stops there and opens its "
                    f"door (see Up-peak){unless_sent(spec)}."]
        return []

    def door_rules(self, spec, p):
        if p["mode"] == "HOLD":
            return [f"While the group is in up-peak, a car that opens at the lobby gets {more_ticks(p['hold'])} "
                    "(see Up-peak)" + ("; a car that reopens (see Doortime) does not" if reopens(spec) else "")
                    + "."]
        return []

    def step_notes(self, spec, p):
        return {"TALLY": ["Then the group enters or leaves up-peak, and idle cars are sent to the lobby (see "
                          "Up-peak)."]}

    def report_lines(self, spec, p):
        return ["`PEAKS <n> <ticks>`, where n is the number of `PEAK UP` events and ticks is the number of ticks of "
                "up-peak that the group counted (see Up-peak)."]

    def shape_calls(self, gen, p, focus):
        if not focus:
            return
        for k, call in enumerate(gen.calls):
            if gen.chance(0.6):
                call.origin, call.dest = 0, gen.other_floor(0)
            if k and gen.chance(0.4):
                call.tick = gen.calls[k - 1].tick
