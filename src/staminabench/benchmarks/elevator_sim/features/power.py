"""Power (see engine/features/power.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.breakdowns import kept_takers
from staminabench.benchmarks.elevator_sim.features.earthquake import before_commands
from staminabench.benchmarks.elevator_sim.texts import and_list, still_lost

CARS = ("A", "MOST")
CALLS = ("DROP", "KEEP")


def freezing_states(spec) -> str:
    states = ["`IDLE`", "`MOVING`", "`OPEN`"] + (["`OPENING`", "`CLOSING`"] if spec.has("doortime") else [])
    return and_list(states, "or")


def emergency_text(p) -> str:
    if p["car"] == "A":
        return "car A"
    return ("the car with the most riders at that moment, each passenger who rides in it counted once, and among "
            "cars with equally many riders, the first in car order")


class PowerDef(FeatureDef):
    NAME = "power"
    TITLE = "Power"
    ADDED = ("Power outages can now happen with the new command POWER: one car runs on emergency power, and the other "
             "cars freeze where they are")
    RESTRICTS_CARS = True

    def sample_params(self, spec, rnd):
        return {"car": rnd.choice(CARS), "calls": rnd.choice(CALLS)}

    def param_changes(self, spec, p, rnd):
        car = ParamChange("car", "MOST", "The car that runs on emergency power in an outage is now the car with the "
                                         "most riders, instead of car A") if p["car"] == "A" else \
            ParamChange("car", "A", "The car that runs on emergency power in an outage is now car A, instead of the "
                                    "car with the most riders")
        calls = ParamChange("calls", "KEEP", "The cars that freeze in an outage now keep their calls, instead of "
                                             "losing them") if p["calls"] == "DROP" else \
            ParamChange("calls", "DROP", "The cars that freeze in an outage now lose their calls, instead of "
                                         "keeping them")
        return [car, calls]

    def section(self, spec, p):
        states = freezing_states(spec)
        head = ("A POWER command at tick t with `ticks=n` starts a power outage, which lasts until power comes back "
                "at tick t + n. A POWER command during an outage does nothing, and the simulator writes nothing for "
                "it.\n\n"
                f"When an outage starts, one car runs on emergency power: {emergency_text(p)}, whatever its state. "
                "The simulator writes `POWER_OFF <car>`, with that car, the emergency car of the outage. "
                + ("Then each call of every other car loses its car. " if p["calls"] == "DROP" else
                   "The other cars keep their calls. ")
                + f"Then every other car that is {states} freezes: it enters the state `FROZEN`.")
        returns = []
        if spec.has("service"):
            returns.append("comes back into service (see Service)")
        if spec.has("breakdowns"):
            returns.append("is repaired (see Breakdowns)")
        if spec.has("maintenance"):
            returns.append("ends its maintenance (see Maintenance)")
        if returns:
            head += (f" A car other than the emergency car that is in another state then freezes when it gets one of "
                     f"those states during the outage, when it {and_list(returns, 'or')}: at the start of the "
                     "commands step, right after the rules that gave it that state, still before the commands (see "
                     "Ticks).")
        frozen = ("A frozen car takes none of the rules of the Ticks section on cars that are `IDLE`, `MOVING` or `OPEN`, while the tally rules that other sections give for every car, or for a car in any other state, apply to it. It stays where it is, at a floor or between two "
                  "floors, and keeps its floor, its direction, its riders, its calls and its door as they were."
                  + (still_lost(spec, kept_takers(spec), "Its calls") if p["calls"] == "KEEP" else "")
                  + " A car that was moving keeps the ticks that it still needed to reach the next floor, and a car that was "
                  "open keeps its door open and keeps its open ticks, which do not go down while it is frozen"
                  + (", and a car that was `OPENING` or `CLOSING` keeps its opening or closing ticks" if
                     spec.has("doortime") else "")
                  + ". No passenger boards a frozen car and no rider alights from it. Its riders stay in the state "
                  "`RIDING`, so that their ride time grows in every tally step. A frozen car is not `IDLE`, so the "
                  "simulation does not end while a car is frozen (see Ticks).\n\n"
                  "During an outage, no car other than the emergency car can take a hall call (see Dispatch "
                  "policy). The emergency car follows the rules of the other sections as usual.")
        back = ("Power comes back at the start of the commands step of tick t + n, before the commands of that tick "
                "(see Ticks): the simulator writes `POWER_ON`, and every frozen car, one by one in car order, gets "
                "back the state that it had when it froze and goes on from where it was. A car that froze at tick f "
                "while it was moving, and would have reached the next floor at tick r without freezing, reaches it "
                "at tick r + (t + n − f). A car that was open takes the doors step of tick t + n with the open ticks "
                "that it kept, and a car that was idle takes the departure step of tick t + n.")
        parts = [head, frozen, back]
        if spec.has("service"):
            mode = spec.param("service", "mode")
            if mode == "NOW":
                rest = ("otherwise, it takes the rules of Service for a car that is going out of service, with every "
                        "rider alighting: an `IDLE` car opens its door at once, an `OPEN` car lets all its riders "
                        "alight and closes its door at once, and a `MOVING` car stops and opens its door at the next "
                        "floor it reaches"
                        + (", while an `OPENING` or `CLOSING` car first becomes `OPEN` at once, without an event, and "
                           "is then treated as an `OPEN` car" if spec.has("doortime") else ""))
            else:
                rest = "otherwise, it delivers its riders and goes out of service as Service says"
            parts.append("A SERVICE command for a frozen car takes effect as Service says: the simulator writes "
                         "`SERVICE <car>`, each of the calls of the car loses its car, and the car is going out of "
                         "service, but it stays frozen until power comes back. When a car that is going out of "
                         "service gets back its state at `POWER_ON`, right after that, before the next car gets back "
                         f"its state, it goes out of service at once when it is `IDLE` and has no riders; {rest}.")
        meets = []
        if spec.has("breakdowns"):
            meets.append("A BREAK command for a frozen car fails, as the car is not `IDLE`, `MOVING` or `OPEN` (see "
                         "Breakdowns).")
        if spec.has("fire"):
            meets.append("A frozen car is under recall during fire service too, and the recall floor is one of its "
                         "stops (see Cars), but the other rules on cars under recall act on it only once power is back "
                         "(see Fire): it does not close its door at the FIRE "
                         "command, and once it gets back its state, a car that is `OPEN` and not parked closes its "
                         "door when its open ticks reach 0, as no passenger may board it. A parked car that freezes "
                         "stays parked, and when a CLEAR command ends fire service while it is frozen, it gets its "
                         "open ticks all the same.")
        if spec.has("earthquake"):
            meets.append("A frozen car is neither `OPEN` nor `MOVING`: its riders stay in it at a QUAKE command, and "
                         "the rules of a quake act on it once power is back, by the state that it gets back (see "
                         "Earthquake). So a car that gets back the state `OPEN` while a quake lasts does not open its "
                         "door then and keeps its riders until it closes its door; when the quake still lasts then, it "
                         "opens its door again in the departure step, as an `IDLE` car with riders does during a "
                         "quake, and its riders leave it.")
        if meets:
            parts.append(" ".join(meets))
        return "\n\n".join(parts)

    def commands(self, spec, p):
        return ["`POWER at=<tick> ticks=<n>` starts a power outage of n ticks, n ≥ 1 (see Power)."]

    def events(self, spec, p):
        return [Event("POWER_OFF", "car", "A power outage started; the car runs on emergency power."),
                Event("POWER_ON", "none", "Power came back.")]

    def car_states(self, spec, p):
        return [("FROZEN", "it is frozen by a power outage, at a floor or between two floors (see Power)")]

    def order_rules(self, spec, p):
        return ["During a power outage, only the emergency car can take a hall call (see Power)."]

    def step_notes(self, spec, p):
        text = "when power comes back at tick t, it comes back"
        if spec.has("service") or spec.has("breakdowns") or spec.has("maintenance"):
            text += ", and otherwise, during an outage, the cars that must freeze freeze"
        return {"COMMANDS": [before_commands(spec, self.NAME, text + " (see Power).")]}

    def car_fields(self, spec, p):
        return ["`<frozen>` is the number of ticks at whose tally step the car was frozen"]

    def extra_commands(self, gen, p, focus):
        commands = []
        for _ in range(gen.rnd.randint(1, 2) if focus else (1 if gen.chance(0.3) else 0)):
            tick = gen.rnd.randint(1, 22)
            commands.append((tick, f"POWER at={tick} ticks={gen.rnd.randint(2, 8)}"))
        return commands
