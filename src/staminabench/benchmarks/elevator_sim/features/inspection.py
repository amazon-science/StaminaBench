"""Inspection (see engine/features/inspection.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.breakdowns import before_commands, car_commands
from staminabench.benchmarks.elevator_sim.texts import and_list, still_lost, ticks_text

CALLS = ("KEEP", "DROP")
STOPS = ("RIDERS", "ALWAYS")


def not_stopping(spec):
    """The cars that the rule of Inspection on the floors that a car reaches does not make stop, as clauses (in the
    engine, the hooks `passes` of Fire, Independent, Floorclose, Express and VIP come before Inspection.stop_reason)."""
    others = []
    if spec.has("fire"):
        others.append("under recall")
    if spec.has("independent"):
        others.append("an independent car")
    if spec.has("express"):  # Express.passes comes before Inspection.stop_reason in the engine
        others.append("the express car at a floor that it does not serve (see Express)")
    if spec.has("floorclose"):
        others.append("at a closed floor (see Closed floors)")
    if spec.has("vip") and spec.param("vip", "mode") == "EXPRESS":
        others.append("a car with at least one VIP rider, which stops only at the destinations of its riders "
                      "(see VIP)")
    return others


class InspectionDef(FeatureDef):
    NAME = "inspection"
    TITLE = "Inspection"
    ADDED = "Cars can now be put in inspection mode for some ticks with the new command INSPECT"
    RESTRICTS_CARS = True

    def sample_params(self, spec, rnd):
        return {"calls": rnd.choice(CALLS), "stops": rnd.choice(STOPS)}

    def param_changes(self, spec, p, rnd):
        calls = ParamChange("calls", "DROP", "A car that enters inspection mode now loses its calls, instead of "
                                             "keeping them") if p["calls"] == "KEEP" else \
            ParamChange("calls", "KEEP", "A car that enters inspection mode now keeps its calls, instead of losing "
                                         "them")
        stops = ParamChange("stops", "ALWAYS", "A car in inspection mode now stops at every floor it reaches, also "
                                               "when it has no riders") if p["stops"] == "RIDERS" else \
            ParamChange("stops", "RIDERS", "A car in inspection mode now stops at every floor it reaches only while "
                                           "it has riders")
        return [calls, stops]

    def section(self, spec, p):
        keep = p["calls"] == "KEEP"
        head = ("An INSPECT command puts a car in inspection mode for a number of ticks. When the elevator group has "
                "no car of that letter, or the car is in inspection mode, the simulator writes `INSPECT_FAILED "
                "<car>`, and nothing else happens. Otherwise the simulator writes `INSPECT <car>`, "
                + ("" if keep else "each of the calls of the car loses its car, ")
                + "and the car is in inspection mode, whatever its state. A car that enters inspection mode at tick t "
                "with an INSPECT command of n ticks leaves it at the start of the commands step of tick t + n, "
                "before the commands of that tick (see Ticks): the simulator writes `INSPECT_END <car>`.")
        # a car in inspection mode with riders stops at every floor it reaches, so that Bypass never takes its calls
        lost = still_lost(spec, ("keep", "express", "fussy", "reassign", "callage", "repress", "nightmode"),
                          "These calls", "")
        rules = ("A car in inspection mode takes no hall call" + (", but it keeps the calls that it has and stops for "
                                                                 "them by the rules of Cars" if keep else "")
                 + ("." + lost if keep and lost else "")
                 + ". It travels 1 tick slower per floor, and it stops and opens its door at every floor it reaches"
                 + (" while it has riders" if p["stops"] == "RIDERS" else "")
                 + (", but for the cars that Cars names" if not_stopping(spec) else "")
                 + " (see Cars). Inspection mode "
                 "changes nothing else: passengers board and alight by the rules of Cars, and a car in another state "
                 "than `IDLE`, `MOVING` or `OPEN` stays in inspection mode until its inspection ends. Inspection mode does not "
                 "keep the simulation going: when the simulation ends before an inspection ends, its `INSPECT_END` "
                 "event is not written.")
        return "\n\n".join([head, rules])

    def commands(self, spec, p):
        return ["`INSPECT at=<tick> car=<car> ticks=<n>` puts a car in inspection mode for n ticks, n ≥ 1 (see "
                "Inspection)."]

    def workload_notes(self, spec, p):
        return ["The car of an INSPECT command is one of the letters A, B and C, whether the elevator group has that "
                "car or not."]

    def events(self, spec, p):
        return [Event("INSPECT", "car", "The car entered inspection mode."),
                Event("INSPECT_FAILED", "car", "An INSPECT command could not put the car in inspection mode."),
                Event("INSPECT_END", "car", "The car left inspection mode.")]

    def order_rules(self, spec, p):
        return ["A car in inspection mode cannot take a hall call (see Inspection)."]

    def travel_rules(self, spec, p):
        adders = [title for name, title in (("accel", "Accel"), ("speeds", "Speeds")) if spec.has(name)]
        more = f", before the ticks that {' and '.join(adders)} {'add' if len(adders) > 1 else 'adds'}" if adders else ""
        return [f"A car in inspection mode takes 1 tick more: {ticks_text(spec.travel + 1)} to travel to the next "
                f"floor{more}. Whether it is in inspection mode is looked at when it departs and each time it goes on past "
                "a floor, so that a car that enters or leaves inspection mode while it moves keeps the ticks that it "
                "got for the floor it moves to."]

    def stop_rules(self, spec, p):
        others = not_stopping(spec)
        when = " while it has riders" if p["stops"] == "RIDERS" else ""
        if others:
            return [f"A car in inspection mode also stops and opens its door at every floor it reaches{when} (see "
                    f"Inspection), unless it is {and_list(others, 'or')}."]
        return [f"A car in inspection mode also stops and opens its door at every floor it reaches{when} (see "
                "Inspection)."]

    def step_notes(self, spec, p):
        return {"COMMANDS": [before_commands(spec, self.NAME, "the cars whose inspection ends at tick t leave "
                                                             "inspection mode, in car order (see Inspection).")]}

    def car_fields(self, spec, p):
        return ["`<inspected>` is the number of `OPEN` events of the car while it was in inspection mode"]

    def extra_commands(self, gen, p, focus):
        return car_commands(gen, focus, lambda tick, car: f"INSPECT at={tick} car={car} ticks={gen.rnd.randint(2, 10)}")
