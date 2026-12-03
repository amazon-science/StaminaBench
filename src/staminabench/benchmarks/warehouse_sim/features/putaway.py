"""Putaway (see engine/features/putaway.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import ticks_text


def order_text(p) -> str:
    if p["order"] == "FIRST":
        return ("Putaway tasks come before every pick task: when a putaway task waits, the picker takes the first "
                "waiting putaway task instead of a pick task, whether or not the task queue holds pick tasks that "
                "it could take.")
    return ("Putaway tasks come after every pick task: the picker takes a pick task as usual when the task queue "
            "holds one that it can take, and only when it finds none does it take the first waiting putaway task, "
            "if one waits.")


def reorder_text(spec) -> str:
    if not spec.has("reorder"):
        return ""
    return (" Units that arrive from the supplier take effect as a RECEIVE command (see Reorder), so that their lot "
            "needs a putaway too.")


class PutawayDef(FeatureDef):
    NAME = "putaway"
    TITLE = "Putaway"
    ADDED = "A received lot must now be put away by a picker before it offers units"
    RESTRICTS_LOTS = True

    def sample_params(self, spec, rnd):
        return {"order": rnd.choice(("FIRST", "LAST")), "ticks": rnd.choice((1, 2))}

    def param_changes(self, spec, p, rnd):
        order = "LAST" if p["order"] == "FIRST" else "FIRST"
        ticks = 3 - p["ticks"]
        return [
            ParamChange("order", order, "Putaway tasks now come before every pick task" if order == "FIRST"
                        else "Putaway tasks now come after every pick task"),
            ParamChange("ticks", ticks, f"A putaway now takes {ticks_text(ticks)} instead of "
                                        f"{ticks_text(p['ticks'])}"),
        ]

    def section(self, spec, p):
        ticks = ticks_text(p["ticks"])
        first = " ".join([
            "A lot that a RECEIVE command creates must be put away by a picker before it offers units: until it is "
            "stored, it offers no unit to any line. When the lot is created, right after its `RECEIVE` event, its "
            "putaway task is created, and no event is written. A lot that is created in any other way needs no "
            "putaway: it offers units from its creation." + reorder_text(spec),
            "A putaway task is not a pick task: it has no task number and holds no units, it is not in the task "
            "queue, and the rules of other sections on tasks are about pick tasks only. The putaway tasks that wait "
            "are taken in the order of the numbers of their lots, the smallest first.",
        ])
        second = " ".join([
            "In the picking step, the pickers take putaway tasks at their turn "
            + ("in the order in which the picking step takes the pickers, their turn order (see Picking turns)"
               if spec.has("pickorder") else "in picker order")
            + ": each picker that may take a task at its turn (see Picking) can take a putaway task, by the rule "
            "below, also when the task queue holds no pick task that it can take, and a picker that may not take a task in this step, such as a picker that is "
            "not `IDLE`, takes no putaway task either.", order_text(p),
            "When a picker takes a putaway task, the simulator writes `PUTAWAY <picker> "
            f"<lot>`, the putaway task no longer waits, and the picker becomes `STORING` with {ticks} remaining. A "
            "`STORING` picker is neither `IDLE` nor `BUSY`: it takes no task, and its tally steps do not count as "
            "busy ticks.",
        ])
        third = ("In the completion step, after the busy pickers and at the point of the step that Ticks gives, the "
                 "remaining ticks of every `STORING` picker go down by 1, one picker after another in picker order, "
                 "and a picker whose remaining ticks reach 0 stores its lot: the simulator writes `STORED <picker> "
                 "<lot>`, and the picker becomes `IDLE`, so that it can take a task in the picking step of that tick. "
                 "From then on the lot offers units as usual. A putaway that a picker begins at tick t ends at tick "
                 f"t + {p['ticks']}.")
        meetings = []
        if spec.has("expiry"):
            meetings.append("A lot that expires before it is stored keeps its putaway task, which is taken and "
                            "finished as usual; once stored, the lot still offers nothing, as it is expired.")
        if spec.has("breaks"):
            meetings.append("When a BREAK command names a `STORING` picker, its putaway stops at once, before the "
                            "command takes effect: the putaway task waits again, the remaining ticks of the picker "
                            "are lost, and the picker becomes `IDLE`, so that the command finds an `IDLE` picker, "
                            "which begins its break at once. No event is written for the stop.")
        return "\n\n".join([first, second, third] + ([" ".join(meetings)] if meetings else []))

    def events(self, spec, p):
        return [Event("PUTAWAY", "picker, lot", "The picker began to put the lot away."),
                Event("STORED", "picker, lot", "The picker stored the lot.")]

    def lot_rules(self, spec, p):
        return ["A line may not take units from a lot that is not yet stored (see Putaway)."]

    def picker_states(self, spec, p):
        return [("STORING", "it puts a lot away")]

    def task_rules(self, spec, p):
        return ["An `IDLE` picker may take a putaway task instead of a pick task (see Putaway)."]

    def step_notes(self, spec, p):
        return {"COMPLETION": ["Then the remaining ticks of the `STORING` pickers go down, and pickers store their "
                               "lots (see Putaway)."]}

    def picker_report_fields(self, spec, p):
        return ["`<stored>` is the number of lots that the picker stored"]
