"""Breaks (see engine/features/breaks.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import after_picked, picking_droppers


def busy_text(spec, p) -> str:
    if p["mode"] == "AFTER":
        given = after_picked(spec)
        return ("A `BUSY` picker goes on with its task and begins the break when it finishes it: right after its "
                f"`PICKED` event{given}, the simulator writes `BREAK <picker> <ticks>`, and the picker becomes `AWAY` "
                "instead of `IDLE`. Its break lasts the ticks of the command from the tick at which it begins. Until "
                "then, the break is pending.")
    return ("A `BUSY` picker stops its task at once: the task waits in the task queue again, with its number and its "
            "units, which stay reserved, and the remaining ticks of the picker are lost. Then the simulator writes "
            "`BREAK <picker> <ticks>`, and the picker becomes `AWAY`.")


def dropped_text(spec) -> str:
    return (f"When the task of a picker whose break is pending is dropped (see {' and '.join(picking_droppers(spec))}), the "
            "picker begins its "
            "break at once: right after the task is dropped, the simulator writes `BREAK <picker> <ticks>`, and the "
            "picker becomes `AWAY` instead of `IDLE`.")


def stopped_cancelled_text() -> str:
    return ("A task that a `BUSY` picker stops waits in the task queue again even when its order is cancelled: it is "
            "taken and picked like any other waiting task, and when a picker finishes it, its line gives the picked "
            "units back as Cancellations says.")


class BreaksDef(FeatureDef):
    NAME = "breaks"
    TITLE = "Breaks"
    ADDED = "Pickers can now be sent on breaks with a BREAK command"

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(("AFTER", "NOW"))}

    def param_changes(self, spec, p, rnd):
        mode = "NOW" if p["mode"] == "AFTER" else "AFTER"
        return [ParamChange("mode", mode, "A busy picker that is sent on a break now stops its task at once"
                            if mode == "NOW" else
                            "A busy picker that is sent on a break now finishes its task before the break")]

    def section(self, spec, p):
        return "\n\n".join([
            "A `BREAK` command sends a picker on a break of `ticks` ticks. When the warehouse has no picker of that "
            f"name, or the picker is `AWAY`{' or has a pending break' if p['mode'] == 'AFTER' else ''}, the command "
            "does nothing but write `BREAK_FAILED "
            "<picker>`, with the picker of the command. An `IDLE` picker begins the break at once: the simulator "
            "writes `BREAK <picker> <ticks>`, and the picker becomes `AWAY`. " + busy_text(spec, p),
            "A picker that is `AWAY` takes no task. A break that begins at tick t ends at tick t + ticks: in the "
            "completion step of that tick, after the busy pickers and at the point of that step that Ticks gives, "
            "the picker comes back: the simulator writes "
            "`BACK <picker>`, and the picker becomes `IDLE`, so that it can take a task in the picking step of that "
            "tick. When several pickers come back at the same tick, they come back in picker order.",
        ] + ([dropped_text(spec)] if p["mode"] == "AFTER" and picking_droppers(spec) else [])
          + ([stopped_cancelled_text()] if spec.has("cancel") and p["mode"] == "NOW"
             and spec.param("cancel", "picking") == "FINISH" else []))

    def commands(self, spec, p):
        return ["`BREAK at=<tick> picker=<picker> ticks=<ticks>`: the picker goes on a break (see Breaks)."]

    def workload_notes(self, spec, p):
        return ["The `picker` of a BREAK command is `P` followed by a number from 1 to 4, which need not be a "
                "picker of the warehouse, and its `ticks` is 1 or more."]

    def events(self, spec, p):
        return [Event("BREAK", "picker, ticks", "The picker began a break of the ticks."),
                Event("BACK", "picker", "The picker came back from its break."),
                Event("BREAK_FAILED", "picker", "A BREAK command could not send the picker on a break.")]

    def picker_states(self, spec, p):
        return [("AWAY", "it is on a break")]

    def task_rules(self, spec, p):
        return ["A picker that is `AWAY` is not `IDLE`, so it takes no task (see Breaks)."]

    def step_notes(self, spec, p):
        return {"COMPLETION": ["Then the pickers whose break ends at tick t come back (see Breaks)."],
                "TALLY": ["The away ticks of every `AWAY` picker grow by 1."]}

    def picker_report_fields(self, spec, p):
        return ["`<away>` is the number of tally steps in which the picker was `AWAY` when the away ticks grew, at "
                "the point of the tally step that Ticks gives, also when it began its break earlier in that step"]

    def extra_commands(self, gen, p, focus):
        n = gen.rnd.randint(2, 4) if focus else gen.rnd.choice((0, 0, 1))
        commands = []
        for _ in range(n):
            k = gen.rnd.choice((1, 1, 2, 2, 3, 4)) if gen.chance(0.92) else gen.rnd.choice((1, 2, 3, 4))
            tick = gen.rnd.randint(0, min(gen.end - 1, 22))
            commands.append((tick, f"BREAK at={tick} picker=P{k} ticks={gen.rnd.randint(1, 6)}"))
        return commands
