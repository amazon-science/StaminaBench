"""Earthquake (see engine/features/earthquake.py)."""

from staminabench.benchmarks.elevator_sim.features.base import LEFT_STATE, Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list, still_lost

RIDERS = ("WAIT", "LEAVE")
CALLS = ("DROP", "KEEP")
# The features whose cars change at the start of the commands step, before the commands, in registry order (the
# list of Breakdowns, then the features of batch E1).
BEFORE_COMMANDS = ("service", "breakdowns", "maintenance", "inspection", "earthquake", "power")


def before_commands(spec, name: str, text: str) -> str:
    """A note of the commands step on something that happens before the commands, after the notes of the features
    before `name` that do the same."""
    earlier = any(spec.has(n) for n in BEFORE_COMMANDS[:BEFORE_COMMANDS.index(name)])
    return ("Then, still before the commands, " if earlier else "Before the commands, ") + text


def under_recall(spec) -> str:
    return ", except a car under recall (see Fire)" if spec.has("fire") else ""


def not_recalled(spec) -> str:
    return " that is not under recall (see Fire)" if spec.has("fire") else ""


def riders_text(p) -> str:
    """What happens to the riders of a car that opens during a quake."""
    if p["riders"] == "WAIT":
        return ("Every rider alights, one by one in boarding order, not only those whose destination is the floor: "
                "the simulator writes `ALIGHT <passenger> <car>` for each. A rider whose destination is the floor "
                "arrives there as usual (see Cars); any other rider begins to wait at that floor, as a passenger who "
                "has just arrived there (see Passengers), right after its `ALIGHT` event.")
    return ("The riders who alight by the rules of Cars alight first, as usual. Then each rider who is still in the "
            "car, one by one in boarding order, leaves the car and the building: the simulator writes `ESCAPE "
            "<passenger> <car>`, and the passenger leaves the car and terminates in the state `LEFT`.")


def before_departure(spec) -> str:
    """The rules of the departure step before the rule of the quake that still act on an idle car during a quake, or
    '' (in the engine, the hooks `depart_instead` of Independent and Maintenance come before that of Earthquake)."""
    rules = []
    if spec.has("independent"):
        rules.append("an independent car with no riders opens its door at its floor (see Independent service)")
    if spec.has("maintenance"):
        rules.append("a due car at the lobby goes into maintenance by the rules of Maintenance"
                     if spec.param("maintenance", "where") == "LOBBY" else
                     "a due car goes into maintenance by the rules of Maintenance")
    if not rules:
        return ""
    return f". The rules of that step that come before this one apply first, also during a quake: {and_list(rules)}"


def kept_lost(spec) -> str:
    """With calls KEEP: the rules of CALL_TAKERS (texts.py) that still take the calls that cars kept during a quake, as
    a sentence that ends without a period, or ''. A car opens and closes its door during a quake, but no car can take
    a call and no passenger boards, so that Reassign, Call age and Bypass take no call then, and Fussy passengers
    only by refusals that came before the quake (mode KEEP)."""
    fussy = ("fussy",) if spec.has("fussy") and spec.param("fussy", "call") == "KEEP" else ()
    lost = still_lost(spec, ("keep", "express", "repress", "nightmode") + fussy, "These calls", "")
    return "." + lost if lost else ""


class EarthquakeDef(FeatureDef):
    NAME = "earthquake"
    TITLE = "Earthquake"
    ADDED = ("Earthquakes can now strike with the new command QUAKE: every car stops at the next floor and lets its "
             "riders out, and for some ticks no car departs")
    RESTRICTS_CARS = True
    RESTRICTS_BOARDING = True

    def sample_params(self, spec, rnd):
        return {"riders": rnd.choice(RIDERS), "calls": rnd.choice(CALLS)}

    def param_changes(self, spec, p, rnd):
        riders = ParamChange("riders", "LEAVE", "The riders of a car that opens during a quake now leave the "
                                                "building, instead of waiting at that floor") \
            if p["riders"] == "WAIT" else \
            ParamChange("riders", "WAIT", "The riders of a car that opens during a quake now wait at that floor, "
                                          "instead of leaving the building")
        calls = ParamChange("calls", "KEEP", "The hall calls that have a car when a quake strikes now keep it, "
                                             "instead of losing it") if p["calls"] == "DROP" else \
            ParamChange("calls", "DROP", "The hall calls that have a car when a quake strikes now lose it, instead "
                                         "of keeping it")
        return [riders, calls]

    def section(self, spec, p):
        recall = under_recall(spec)
        head = ("A QUAKE command starts a quake, or makes the quake that lasts already last longer. A QUAKE command "
                "at tick t with `ticks=n` makes a quake last until tick e, where e is t + n, or the tick at which "
                "the quake that lasts already ends when that is later: the simulator writes `QUAKE <e>`, with that "
                "tick. "
                + ("Then every hall call that is assigned to a car loses its car. " if p["calls"] == "DROP" else
                   "The hall calls that are assigned to cars keep their cars. ")
                + f"Then every car that is `OPEN`{recall}, one by one in car order, takes the direction `NONE`, and "
                + ("all its riders leave it at once, one by one in boarding order, as the riders who leave a car that "
                   "opens during a quake (see below)." if p["riders"] == "WAIT" else
                   "all its riders leave it and the building at once, one by one in boarding order: for each, the "
                   "simulator writes `ESCAPE <passenger> <car>`, and the passenger terminates in the state `LEFT`. "
                   "The car does not open at the QUAKE command, so no rider alights by the rules of Cars then: a "
                   "rider whose destination is the floor of the car leaves the car and the building in this way "
                   "too."))
        rules = [
            "no car can take a hall call (see Dispatch policy), and no passenger may board a car (see Cars)"
            + (". The calls that cars kept stay their calls and stay their stops" + kept_lost(spec)
               if p["calls"] == "KEEP" else ""),
            "a moving car stops and opens its door at the next floor that it reaches (see Cars)",
            "a car that opens its door takes the direction `NONE`, whatever the rules of Cars give, and its riders "
            "leave it (see below)",
            "in the departure step, an `IDLE` car does not depart: it opens its door at its floor when it has riders, "
            "and otherwise it stays `IDLE` (see Ticks)" + before_departure(spec),
        ]
        during = (f"While a quake lasts, these rules act on every car{recall}:\n\n"
                  + "\n".join(f"- {r};" for r in rules[:-1]) + f"\n- {rules[-1]}.")
        if spec.has("fire"):
            during += ("\n\nA car under recall follows the rules of Fire alone; when fire service ends during a "
                       "quake, the rules of the quake act on it from then on.")
        leave = "When a car opens its door during a quake, its riders leave it as follows. " + riders_text(p)
        if spec.has("cancel") and spec.param("cancel", "riders") == "NEXT" and p["riders"] == "WAIT":
            leave += (" A rider whose cancel is pending is cancelled right after its `ALIGHT` event instead of "
                      "waiting (see Cancel).")
        end = ("A quake that lasts until tick e ends at the start of the commands step of tick e, before the "
               "commands of that tick (see Ticks): the simulator writes `QUAKE_END`. A quake does not keep the "
               "simulation going: when the simulation ends before the quake ends, `QUAKE_END` is not written.")
        parts = [head, during, leave, end]
        meets = []
        if spec.has("breakdowns"):
            meets.append("A broken car is neither `OPEN` nor `MOVING`: its riders stay in it at a QUAKE command, and "
                         "the rules of the quake act on it from its repair on, by the state that it gets back (see "
                         "Breakdowns). So a car repaired while it is open keeps its riders until it closes its door, "
                         "and then opens again in the departure step.")
        if spec.has("doortime"):
            meets.append("A car that is `OPENING` or `CLOSING` at a QUAKE command is not `OPEN`: an `OPENING` car "
                         "takes the direction `NONE` and its riders leave it when its door is open, and a `CLOSING` "
                         "car closes its door, and then opens it again in the departure step when it has riders "
                         "(see Doortime).")
            if spec.has("holddoor"):  # Doortime.reopen calls none of the hooks of Earthquake
                meets.append("A `CLOSING` car that a HOLD command makes reopen during a quake (see Holddoor) writes no "
                             "`OPEN` event (see Doortime), so it does not open its door for the rules above: it keeps "
                             "its direction and its riders, and as no passenger may board it, it closes its door by "
                             "the rules of Cars; the rules of the quake then act on it as on any other `IDLE` car.")
        if spec.has("service"):
            # Service.alights comes before the riders rule of the quake (Earthquake.on_open, mode LEAVE)
            meets.append("A car that is going out of service follows these rules too"
                         + ((", and its riders who alight by the rules of Service begin to wait as Service says"
                             if p["riders"] == "WAIT" else
                             ", but when it opens its door during a quake, all its riders alight by the rules of "
                             "Service, which come before the rules above on the riders of a car that opens during a "
                             "quake: none of them leaves the car with an `ESCAPE` event, and each of them arrives "
                             + ("there, begins to wait there or is cancelled"
                                if spec.has("cancel") and spec.param("cancel", "riders") == "NEXT" else
                                "there or begins to wait there") + " as Service says")
                            if spec.param("service", "mode") == "NOW" else "")
                         + ". A car that goes out of service in the departure step (see Service) does so during a "
                         "quake too.")
        if meets:
            parts.append(" ".join(meets))
        return "\n\n".join(parts)

    def commands(self, spec, p):
        return ["`QUAKE at=<tick> ticks=<n>` starts a quake of n ticks, n ≥ 1 (see Earthquake)."]

    def events(self, spec, p):
        events = [Event("QUAKE", "tick", "A quake struck; it lasts until the tick."),
                  Event("QUAKE_END", "none", "The quake ended.")]
        if p["riders"] == "LEAVE":
            events.append(Event("ESCAPE", "passenger, car", "The passenger left the car and the building during a "
                                                            "quake."))
        return events

    def states(self, spec, p):
        return [LEFT_STATE] if p["riders"] == "LEAVE" else []

    def passenger_rules(self, spec, p):
        if p["riders"] == "WAIT":
            return ["A passenger also begins to wait at a floor when it alights there during a quake before its "
                    "destination (see Earthquake)."]
        return []

    def order_rules(self, spec, p):
        return ["While a quake lasts, no car can take a hall call (see Earthquake)."]

    def stop_rules(self, spec, p):
        others = []
        if spec.has("express"):
            others.append("the express car at a floor that it does not serve (see Express)")
        if spec.has("independent"):
            others.append("an independent car (see Independent service)")
        if spec.has("floorclose"):
            others.append("a car at a closed floor (see Closed floors)")
        text = (f"While a quake lasts (see Earthquake), every moving car{not_recalled(spec)} stops and opens its "
                "door at the next floor that it reaches, whatever the reasons to stop and the rules of the other "
                "sections that make a car go on or halt there.")
        if others:
            text += f" This holds also for {and_list(others)}."
        return [text]

    def alight_rules(self, spec, p):
        return ["While a quake lasts, all the riders of a car that opens leave it (see Earthquake)."]

    def boarding_rules(self, spec, p):
        return ["While a quake lasts, no passenger may board a car (see Earthquake)."]

    def departure_rules(self, spec, p):
        recall = " and that is not under recall (see Fire)" if spec.has("fire") else ""
        return [f"While a quake lasts (see Earthquake), a car to which none of the rules above applies{recall} "
                "opens its door at its floor when it has riders, and otherwise does nothing in this step: it "
                "stays `IDLE` and keeps its direction. The rules after this one and the choice below do not apply "
                "to it."]

    def step_notes(self, spec, p):
        return {"COMMANDS": [before_commands(spec, self.NAME, "when the quake ends at tick t, it ends (see "
                                                             "Earthquake).")]}

    def report_lines(self, spec, p):
        return ["`QUAKETIME <n>`, where n is the number of ticks at whose tally step a quake lasted."]

    def extra_commands(self, gen, p, focus):
        commands = []
        for _ in range(gen.rnd.randint(1, 2) if focus else (1 if gen.chance(0.3) else 0)):
            tick = gen.rnd.randint(1, 22)
            commands.append((tick, f"QUAKE at={tick} ticks={gen.rnd.randint(2, 8)}"))
        return commands
