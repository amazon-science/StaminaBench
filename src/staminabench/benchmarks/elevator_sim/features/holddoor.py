"""Holddoor (see engine/features/holddoor.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.texts import and_list


def none_text(spec) -> str:
    """The sections that give an idle car that a HOLD command opens the direction `NONE`, or '' (in the engine, the
    hooks `open_direction` of Fire, Independent and Earthquake)."""
    titles = [t for name, t in (("fire", "Fire"), ("independent", "Independent service"), ("earthquake", "Earthquake"))
              if spec.has(name)]
    text = (f", or the direction `NONE` when the rules of {and_list(titles, 'or')} give that direction to a car that "
            "opens its door, whatever the rules of Cars give") if titles else ""
    if spec.has("earthquake"):
        text += (". This holds also while a quake lasts: the car opens its door, and its riders leave it as Earthquake "
                 "says for a car that opens during a quake")
    if forced_halt(spec):
        text += (". A car that is going out of service and halted before the stop that Service gives it opens its "
                 "door as at that stop, with the direction `NONE`, and all its riders alight (see Service)")
    return text


def forced_halt(spec) -> bool:
    """Whether a moving car that is going out of service (mode NOW) can halt before its forced stop, at a closed floor
    or at a floor that the express car does not serve, and so be `IDLE` at a HOLD command (Service.forced stays until
    the car opens its door)."""
    return (spec.has("service") and spec.param("service", "mode") == "NOW"
            and (spec.has("floorclose") or spec.has("express")))


class HolddoorDef(FeatureDef):
    NAME = "holddoor"
    TITLE = "Holddoor"
    ADDED = "The door of a car can now be held open for more ticks with the new command HOLD"

    def sample_params(self, spec, rnd):
        return {"moving": rnd.choice(("NEXT", "FAIL"))}

    def param_changes(self, spec, p, rnd):
        if p["moving"] == "NEXT":
            return [ParamChange("moving", "FAIL", "A HOLD command for a moving car now fails, instead of holding "
                                                  "the door at the next opening of the car")]
        return [ParamChange("moving", "NEXT", "A HOLD command for a moving car now holds the door at the next "
                                              "opening of the car, instead of failing")]

    def section(self, spec, p):
        head = ("A HOLD command holds the door of a car open for n more ticks. It takes effect in the commands "
                "step, in file order with the other commands. When the elevator group has no car of its letter, the "
                "simulator writes `HOLD_FAILED <car>`, and nothing else happens. Otherwise, by the state of the "
                "car:")
        cases = [
            "`OPEN`: the simulator writes `HOLD <car>`, and the open ticks of the car grow by n.",
            "`IDLE`: the simulator writes `HOLD <car>`, a hold of n waits for the next `OPEN` event of the car, and "
            "the car opens its door at its floor at once, with the direction that the rules of Cars give"
            f"{none_text(spec)}.",
        ]
        if p["moving"] == "NEXT":
            cases.append("`MOVING`: the simulator writes `HOLD <car>`, and a hold of n waits for the next `OPEN` "
                         "event of the car, whenever that comes.")
        else:
            cases.append("`MOVING`: the simulator writes `HOLD_FAILED <car>`, and nothing else happens.")
        if spec.has("doortime"):
            cases += [
                "`OPENING`: the simulator writes `HOLD <car>`, and a hold of n waits for the next `OPEN` event of "
                "the car, whenever that comes.",
                "`CLOSING`: the simulator writes `HOLD <car>`, then the car reopens at once (see Doortime), "
                "whatever the rules of Doortime say on who makes a car reopen, and then its open ticks grow by n.",
            ]
        cases.append("In any other state: the simulator writes `HOLD_FAILED <car>`, and nothing else happens.")
        tail = ("At an `OPEN` event, a car gets n more open ticks than it would get otherwise for each hold of n "
                "that waits for that event; the holds that wait for one event add up, and they stop waiting then.")
        if spec.has("doortime") or spec.has("service"):
            tail += " A hold waits until the car writes an `OPEN` event, however long that takes"
            if spec.has("doortime"):
                without = "such as a car that reopens"
                if spec.has("service") and spec.param("service", "mode") == "NOW":
                    without += " or an `OPENING` car that a SERVICE command takes out of service"
                without += " (see Doortime)"
                tail += (f": a car that becomes `OPEN` without an `OPEN` event, {without}, does not take the holds "
                         "that wait, and they still wait for its next `OPEN` event")
            if spec.has("service"):
                tail += ", also when the car goes out of service and comes back first (see Service)"
            tail += "."
        return head + "\n\n" + "\n".join(f"- {c}" for c in cases) + "\n\n" + tail

    def commands(self, spec, p):
        return ["`HOLD at=<tick> car=<car> ticks=<n>` holds the door of a car open for n more ticks, n ≥ 1 (see "
                "Holddoor)."]

    def workload_notes(self, spec, p):
        return ["The car of a HOLD command is one of the letters A, B and C, whether the elevator group has that car "
                "or not."]

    def events(self, spec, p):
        return [Event("HOLD", "car", "A HOLD command held the door of the car open for more ticks."),
                Event("HOLD_FAILED", "car", "A HOLD command could not hold the door of the car.")]

    def door_rules(self, spec, p):
        return ["A HOLD command can give a car more open ticks (see Holddoor)."]

    def car_fields(self, spec, p):
        return ["`<holds>` is the number of `HOLD` events of the car"]

    def extra_commands(self, gen, p, focus):
        commands = []
        for _ in range(gen.rnd.randint(2, 4) if focus else (1 if gen.chance(0.4) else 0)):
            car = gen.rnd.choice("ABC" if gen.chance(0.1) else gen.spec.car_names())
            tick = gen.rnd.randint(0, 25)
            commands.append((tick, f"HOLD at={tick} car={car} ticks={gen.rnd.randint(1, 4)}"))
        return commands
