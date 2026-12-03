"""Doortime (see engine/features/doortime.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list, ticks_text


def restricted(spec) -> bool:
    """Whether a feature restricts who may board a car (see Cars)."""
    from staminabench.benchmarks.elevator_sim.describe import boarding_restricted
    return boarding_restricted(spec)


def reopens(spec) -> bool:
    """Whether a car can reopen: Doortime is on, and a passenger (parameter reopen ON) or a HOLD command can make a
    `CLOSING` car reopen."""
    return spec.has("doortime") and (spec.param("doortime", "reopen") == "ON" or spec.has("holddoor"))


def not_opened_text(spec) -> str:
    """The rules of other sections on a car that opens its door that a car that reopens does not take, or '' (in the
    engine, Doortime.reopen sets the core's open ticks and calls neither Simulator.open nor the hooks dwell_ticks,
    open_direction and on_open; only a HOLD command makes a car under recall or in a quake reopen)."""
    if not reopens(spec):
        return ""
    ticks = [title for name, title, key, value in (
        ("wheelchair", "Wheelchair", None, None), ("uppeak", "Up-peak", "mode", "HOLD"),
        ("crowding", "Crowding", "mode", "TICK"))
        if spec.has(name) and (key is None or spec.param(name, key) == value)]
    keeps = []
    if spec.has("holddoor"):
        if spec.has("earthquake"):
            keeps.append("while a quake lasts (see Earthquake)")
        if spec.has("fire"):
            keeps.append("when it is under recall (see Fire)")
    rules = ([f"It gets no more open ticks than these by the rules of {and_list(ticks)}."] if ticks else []) + (
        [f"It keeps its direction and its riders also {and_list(keeps)}"
         + (", and a car under recall that reopens is not parked." if spec.has("fire") else ".")] if keeps else [])
    if not rules:
        return ""
    return " ".join(["", "A car that reopens has not opened its door for the rules of the other sections on a car that "
                     "opens its door."] + rules)


def crowd_calls(gen, focus: bool) -> None:
    """In focus, some passengers arrive together at the floor of another one, in its direction, so that cars fill
    up and leave passengers behind."""
    if not focus or len(gen.calls) < 3:
        return
    lead = gen.rnd.choice(gen.calls)
    up = lead.dest > lead.origin
    dests = [f for f in range(gen.spec.floors) if (f > lead.origin if up else f < lead.origin)]
    for call in gen.rnd.sample([c for c in gen.calls if c is not lead], min(3, len(gen.calls) - 1)):
        call.origin = lead.origin
        call.dest = gen.rnd.choice(dests)
        call.tick = lead.tick + gen.rnd.randint(0, 2)
    gen.calls.sort(key=lambda c: c.tick)


class DoortimeDef(FeatureDef):
    NAME = "doortime"
    TITLE = "Doortime"
    ADDED = "Opening and closing the door of a car now take time, with the new car states OPENING and CLOSING"

    def sample_params(self, spec, rnd):
        return {"opening": rnd.choice((1, 2)), "closing": rnd.choice((1, 2)), "reopen": rnd.choice(("ON", "OFF"))}

    def param_changes(self, spec, p, rnd):
        opening, closing = 3 - p["opening"], 3 - p["closing"]
        reopen = ParamChange("reopen", "ON", "A passenger who begins to wait at the floor of a closing car in its "
                                             "direction now makes the car reopen") if p["reopen"] == "OFF" else \
            ParamChange("reopen", "OFF", "A passenger who begins to wait at the floor of a closing car no longer "
                                         "makes the car reopen")
        return [reopen,
                ParamChange("opening", opening, f"Opening the door of a car now takes {ticks_text(opening)} instead "
                                                f"of {ticks_text(p['opening'])}"),
                ParamChange("closing", closing, f"Closing the door of a car now takes {ticks_text(closing)} instead "
                                                f"of {ticks_text(p['closing'])}")]

    def section(self, spec, p):
        opening = (f"Opening and closing a door take time. Whenever a rule of any section makes a car open its door "
                   "at its floor, the door begins to open instead: the simulator writes `OPENING <car> <floor>`, and "
                   f"the car becomes `OPENING`, with {p['opening']} opening {'tick' if p['opening'] == 1 else 'ticks'}"
                   " and the direction it had. In each doors step in which a car is `OPENING`, its opening ticks go "
                   "down by 1, and when they reach 0, its door is open: everything that the rules say happens when "
                   "a car opens its door happens then, in that doors step. The car takes its direction, the "
                   "simulator writes `OPEN <car> <floor> <direction>`, the car becomes `OPEN` and gets its open "
                   "ticks, and its riders alight (see Cars).")
        closing = ("Whenever a rule of any section makes a car close its door, the door begins to close instead: the "
                   "simulator writes `CLOSING <car> <floor>`, and the car becomes `CLOSING`, with "
                   f"{p['closing']} closing {'tick' if p['closing'] == 1 else 'ticks'}. In each doors step in which a "
                   "car is `CLOSING`, its closing ticks go down by 1, and when they reach 0, the car closes its door "
                   "as the Cars section says, in that doors step: the simulator writes `CLOSE <car> <floor>`, and "
                   "the car becomes `IDLE`.")
        turns = ("In the doors step, the cars take their turns in car order, and each car takes only the part of the "
                 "step for the state it is in when its turn comes: an `OPENING` car counts down its opening ticks, a "
                 "`CLOSING` car its closing ticks, and an `OPEN` car boards passengers and counts down its open ticks "
                 "(see Cars). So a car whose door is open in a doors step boards passengers from the next doors step "
                 "on, and a car that begins to close in a doors step counts its first closing tick in the next doors "
                 "step, while a car that begins to open in the motion or commands step of a tick counts its first "
                 "opening tick in the doors step of that tick. Riders alight and passengers board only while the car "
                 "is `OPEN`. An `OPENING` or `CLOSING` car is not `IDLE`: the departure step does not take it, and "
                 "the simulation does not end while a car is `OPENING` or `CLOSING`.")
        reopen = ("A car that reopens stops closing: the simulator writes `REOPEN <car>`, and the car becomes `OPEN` "
                  f"again at once, with {spec.dwell} open {'tick' if spec.dwell == 1 else 'ticks'} and its direction. "
                  "It does not write an `OPEN` event, and no rider alights.")
        if p["reopen"] == "ON":
            conditions = ["its direction is the direction of the passenger or `NONE`",
                          f"it has fewer than {spec.capacity} riders"
                          + (" by its riders count (see Cars)" if spec.has("groups") or spec.has("wheelchair")
                             else "")]
            if restricted(spec):
                conditions.append("the passenger may board it (see Cars)")
            reopen += (" When a passenger begins to wait at a floor, at any point of a tick, each car that is "
                       "`CLOSING` at that floor reopens, one after another in car order, right after the passenger's "
                       f"`CALL` event, when {and_list(conditions)}.")
        else:
            reopen += " A passenger who begins to wait at the floor of a `CLOSING` car does not make it reopen."
        reopen += not_opened_text(spec)
        parts = [opening, closing, turns, reopen]
        if spec.has("service") and spec.param("service", "mode") == "NOW":
            parts.append(
                "The rules of Service work in the same way. A car that Service makes open its door with the "
                "direction `NONE` takes that direction, and all its riders alight, when its door is open at the end "
                "of its opening ticks. A car that Service makes close its door at once begins to close at once, and "
                "it goes out of service right after its `CLOSE` event, at the end of its closing ticks. When a "
                "SERVICE command takes an `OPENING` or `CLOSING` car out of service, the car first becomes `OPEN` at "
                "once, without an event, and Service then treats it as an `OPEN` car: all its riders alight at once "
                "and it begins to close.")
        return "\n\n".join(parts)

    def events(self, spec, p):
        return [Event("OPENING", "car, floor", "The door of the car began to open at the floor."),
                Event("CLOSING", "car, floor", "The door of the car began to close at the floor."),
                Event("REOPEN", "car", "The car, whose door was closing, opened it again.")]

    def car_states(self, spec, p):
        return [("OPENING", "it is stopped at a floor and its door is opening"),
                ("CLOSING", "it is stopped at a floor and its door is closing")]

    def door_rules(self, spec, p):
        return ["Opening and closing a door take time, during which the car is `OPENING` or `CLOSING` (see "
                "Doortime)."]

    def step_notes(self, spec, p):
        return {"DOORS": ["Each car that is `OPENING` or `CLOSING` takes its turn in this step too, in car order "
                          "with the open cars: its opening or closing ticks go down (see Doortime)."]}

    def car_fields(self, spec, p):
        return ["`<doors>` is the number of ticks at whose tally step the car was `OPENING` or `CLOSING`"]

    def shape_calls(self, gen, p, focus):
        crowd_calls(gen, focus and gen.chance(0.5))
