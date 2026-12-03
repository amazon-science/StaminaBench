"""Trace (see engine/features/trace.py)."""

from staminabench.benchmarks.elevator_sim.features.base import Event, FeatureDef, ParamChange

MODES = ("ALL", "CHANGED")
FIELDS = ("LEFT", "AGE")


def mode_summary(mode: str) -> str:
    return {"ALL": "for every car at every traced tick",
            "CHANGED": "only for the cars whose floor, state, direction or riders changed since their last `TRACE` "
                       "line"}[mode]


def field_summary(field: str) -> str:
    return {"LEFT": "the ticks left to the next floor or of the door", "AGE": "the age of the state of the car"}[field]


class TraceDef(FeatureDef):
    NAME = "trace"
    TITLE = "Trace"
    ADDED = "The new command TRACE writes a line per car at the end of each tick that it traces"

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES), "field": rnd.choice(FIELDS)}

    def param_changes(self, spec, p, rnd):
        mode = "CHANGED" if p["mode"] == "ALL" else "ALL"
        field = "AGE" if p["field"] == "LEFT" else "LEFT"
        return [
            ParamChange("mode", mode, f"A traced tick now writes a `TRACE` line {mode_summary(mode)}, instead of "
                                      f"{mode_summary(p['mode'])}"),
            ParamChange("field", field, f"The last field of a `TRACE` line is now {field_summary(field)}, instead of "
                                        f"{field_summary(p['field'])}"),
        ]

    def section(self, spec, p):
        traced = ("A TRACE command at tick t with n ticks traces the ticks t to t + n − 1, and changes nothing else. "
                  "A tick is traced when at least one TRACE command traces it; a tick that several TRACE commands "
                  "trace is traced once. Like every command, a TRACE command keeps the simulation going until it has "
                  "taken effect (see Ticks), but not for the ticks that it traces: a traced tick at which the "
                  "simulation has ended, or after it, writes nothing.")
        riders = "riders is the number of its riders"
        if spec.has("groups") or spec.has("wheelchair"):
            riders += (", each rider counted once, whatever number of riders it counts as in the riders count of the "
                       "car (see Cars)")
        if p["field"] == "LEFT":
            cases = ["for a `MOVING` car, the number of ticks until it reaches the next floor: k when, unless "
                     "something stops it before, it reaches that floor in the motion step of tick t + k, where t is "
                     "the traced tick", "for an `OPEN` car, its open ticks at that moment (see Cars)"]
            if spec.has("doortime"):
                cases.append("for an `OPENING` car, its opening ticks, and for a `CLOSING` car, its closing ticks (see "
                             "Doortime)")
            cases.append("for a car in any other state, 0")
            ticks = "ticks is, " + "; ".join(cases) + "."
        else:
            ticks = ("ticks is the age of the state of the car: the number of tally steps in a row, the current one "
                     "included, at whose point of tracing the car was in the state that it has now. Every tally step "
                     "of the run counts for the age, whether its tick is traced or not, and the age looks only at the "
                     "state, not at the floor or the direction. For example, a car that was `IDLE` at the point of "
                     "tracing of tick 3 and `MOVING` at that point of ticks 4 to 7 has the age 4 at tick 7.")
        which = "a line for each car" if p["mode"] == "ALL" else "the lines of the cars"
        lines = ("The point of tracing of a tally step is the moment right after the rules of that step that the "
                 "Ticks section gives before this one. At the point of tracing of each traced tick, the simulator "
                 f"writes {which}, in car order: `TRACE "
                 "<car> <floor> <state> <direction> <riders> <ticks>`, with the car as it is at that moment, where "
                 "floor is the floor of the car, which is the floor where it is, or, while it moves, the floor that "
                 "it last reached or departed from, state is its state (see Cars), direction is its direction, "
                 f"{riders}, and {ticks}")
        parts = [traced, lines]
        if p["mode"] == "CHANGED":
            parts.append("The line of a car is written only when its floor, state, direction or riders differ from "
                         "those of the last `TRACE` line written for that car in the run, or when no `TRACE` line has "
                         "been written for that car yet; its ticks do not count for this. A car whose line is not "
                         "written at a traced tick gets no line at that tick.")
        return "\n\n".join(parts)

    def commands(self, spec, p):
        return ["`TRACE at=<tick> ticks=<n>` traces the cars for n ticks, n ≥ 1 (see Trace)."]

    def events(self, spec, p):
        return [Event("TRACE", "car, floor, state, direction, riders, ticks", "The car as it is at the end of a "
                                                                             "traced tick (see Trace).")]

    def step_notes(self, spec, p):
        return {"TALLY": ["Then, at a traced tick, the cars are traced (see Trace)."]}

    def extra_commands(self, gen, p, focus):
        last = max(call.tick for call in gen.calls)
        n = gen.rnd.randint(2, 3) if focus else (1 if gen.chance(0.4) else 0)
        commands = []
        for _ in range(n):
            tick = gen.rnd.randint(0, last + 8)
            commands.append((tick, f"TRACE at={tick} ticks={gen.rnd.randint(1, 8)}"))
        return commands
