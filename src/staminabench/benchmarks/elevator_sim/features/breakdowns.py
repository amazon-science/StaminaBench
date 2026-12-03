"""Breakdowns (see engine/features/breakdowns.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import still_lost

CALLS = ("DROP", "KEEP")


def kept_takers(spec) -> tuple:
    """The rules of CALL_TAKERS (texts.py) that can take a call from a car that keeps its calls while it neither moves
    nor opens, closes or boards (a broken or frozen car): in mode AWAY, Reassign takes calls only from moving cars."""
    away = spec.has("reassign") and spec.param("reassign", "mode") == "AWAY"
    return tuple(n for n in ("reassign", "callage", "repress", "nightmode") if not (n == "reassign" and away))
# The features whose cars change at the start of the commands step, before the commands, in registry order.
BEFORE_COMMANDS = ("service", "breakdowns", "maintenance", "inspection")


def before_commands(spec, name: str, text: str) -> str:
    """A note of the commands step on something that happens before the commands, after the notes of the features
    before `name` that do the same."""
    earlier = any(spec.has(n) for n in BEFORE_COMMANDS[:BEFORE_COMMANDS.index(name)])
    return ("Then, still before the commands, " if earlier else "Before the commands, ") + text


def car_commands(gen, focus: bool, line, low: int = 1, high: int = 3):
    """(tick, line) of a few commands that name a car, sometimes a car that the group lacks; `line` maps a tick and
    a car letter to the command line."""
    commands = []
    for _ in range(gen.rnd.randint(low, high) if focus else (1 if gen.chance(0.3) else 0)):
        car = gen.rnd.choice("ABC" if gen.chance(0.1) else gen.spec.car_names())
        tick = gen.rnd.randint(1, 25)
        commands.append((tick, line(tick, car)))
    return commands


class BreakdownsDef(FeatureDef):
    NAME = "breakdowns"
    TITLE = "Breakdowns"
    ADDED = "Cars can now break down for some ticks with the new command BREAK"
    RESTRICTS_CARS = True

    def sample_params(self, spec, rnd):
        return {"calls": rnd.choice(CALLS)}

    def param_changes(self, spec, p, rnd):
        if p["calls"] == "DROP":
            return [ParamChange("calls", "KEEP", "A car that breaks down now keeps its calls and can still take hall "
                                                 "calls, instead of losing them")]
        return [ParamChange("calls", "DROP", "A car that breaks down now loses its calls and takes no hall call "
                                             "until its repair, instead of keeping them")]

    def section(self, spec, p):
        drop = p["calls"] == "DROP"
        head = ("A BREAK command breaks a car down for a number of ticks. When the elevator group has no car of that "
                "letter, or the car is not `IDLE`, `MOVING` or `OPEN`, the simulator writes `BREAK_FAILED <car>`, and "
                "nothing else happens. Otherwise the simulator writes `BROKEN <car>`, "
                + ("each of the calls of the car loses its car, " if drop else "")
                + "and the car enters the state `BROKEN`: it is broken until its repair.")
        keeps = "its riders and its door" if drop else "its riders, its calls and its door"
        lost = "" if drop else still_lost(spec, kept_takers(spec), "Its calls")
        broken = ("A broken car takes none of the rules of the Ticks section on cars that are `IDLE`, `MOVING` or `OPEN`, while the tally rules that other sections give for every car, or for a car in any other state, apply to it. It stays where it is, at a floor or between two "
                  f"floors, and keeps its floor, its direction, {keeps} as they were.{lost} A car that was moving keeps "
                  "the ticks that it still needed to reach the next floor, and a car that was open keeps its door "
                  "open and keeps its open ticks, which do not go down while it is broken. No passenger boards a "
                  "broken car and no rider alights from it. Its riders stay in the state `RIDING`, so that their "
                  "ride time grows in every tally step.")
        repair = ("A car that breaks down at tick t with a BREAK command of n ticks is repaired at the start of the "
                  "commands step of tick t + n, before the commands of that tick (see Ticks): the simulator writes "
                  "`REPAIRED <car>`, and the car gets back the state that it had when it broke down, `IDLE`, `MOVING` "
                  "or `OPEN`, and goes on from where it was. A car that was moving and would have reached the next "
                  "floor at tick r without the breakdown reaches it at tick r + n. A car that was open takes the "
                  "doors step of tick t + n with the open ticks that it kept. A car that was idle takes the "
                  "departure step of tick t + n.")
        parts = [head, broken, repair]
        if spec.has("service"):
            rest = ("otherwise, an `IDLE` car opens its door at once, an `OPEN` car lets all its riders alight and "
                    "closes its door at once, and a `MOVING` car stops and opens its door at the next floor it "
                    "reaches, each as Service says for a car that is going out of service, with every rider "
                    "alighting" if spec.param("service", "mode") == "NOW" else
                    "otherwise, it delivers its riders and goes out of service as Service says")
            parts.append("A SERVICE command for a broken car takes effect as Service says: the simulator writes "
                         "`SERVICE <car>`, each of the calls of the car loses its car, and the car is going out of "
                         "service, but it stays broken until its repair. When a car that is going out of service is "
                         "repaired, right after its `REPAIRED` event, it goes out of service at once when it is "
                         f"`IDLE` and has no riders; {rest}.")
        return "\n\n".join(parts)

    def commands(self, spec, p):
        return ["`BREAK at=<tick> car=<car> ticks=<n>` breaks a car down for n ticks, n ≥ 1 (see Breakdowns)."]

    def workload_notes(self, spec, p):
        return ["The car of a BREAK command is one of the letters A, B and C, whether the elevator group has that car "
                "or not."]

    def events(self, spec, p):
        return [Event("BROKEN", "car", "The car broke down."),
                Event("BREAK_FAILED", "car", "A BREAK command could not break the car down."),
                Event("REPAIRED", "car", "The car was repaired.")]

    def car_states(self, spec, p):
        return [("BROKEN", "it is broken down, at a floor or between two floors (see Breakdowns)")]

    def order_rules(self, spec, p):
        if p["calls"] == "DROP":
            return ["A broken car cannot take a hall call (see Breakdowns)."]
        return ["A broken car can take hall calls like a car that is not broken (see Breakdowns)."]

    def step_notes(self, spec, p):
        return {"COMMANDS": [before_commands(spec, self.NAME, "the broken cars whose repair is at tick t are "
                                                             "repaired, in car order (see Breakdowns).")]}

    def car_fields(self, spec, p):
        return ["`<broken>` is the number of ticks at whose tally step the car was broken"]

    def extra_commands(self, gen, p, focus):
        return car_commands(gen, focus, lambda tick, car: f"BREAK at={tick} car={car} ticks={gen.rnd.randint(1, 8)}")
