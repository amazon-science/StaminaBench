"""Picker statistics (see engine/features/pickerstats.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.features.tasklog import stop_rules
from staminabench.benchmarks.warehouse_sim.texts import and_list

COUNTS = ("ORDERS", "ITEMS")
RUNS = ("IDLE", "BUSY")
COUNTED = {"ORDERS": "orders", "ITEMS": "items"}


def line(p) -> str:
    return f"`PICKS <picker> <begun> <units> <{COUNTED[p['count']]}> <idle> <longest>`"


def count_text(p) -> str:
    if p["count"] == "ORDERS":
        return "orders is the number of different orders that these tasks belong to"
    return "items is the number of different items of the lots of these tasks"


def other_states(spec) -> list:
    states = []
    for name, state in (("putaway", "STORING"), ("breaks", "AWAY"), ("shifts", "OFF"), ("idlework", "SWEEP")):
        if spec.has(name):
            states.append(f"`{state}`")
    return states


def run_text(spec, p) -> str:
    others = other_states(spec)
    state, other = ("IDLE", "BUSY") if p["run"] == "IDLE" else ("BUSY", "IDLE")
    return (f"The field longest is the largest number of tally steps in a row in which the picker was `{state}` at "
            f"that moment, 0 when it was never `{state}` there: a tally step in which it is in any other state, such "
            f"as {and_list([f'`{other}`'] + others, 'or')}, ends a run.")


def meetings_text(spec, p) -> str:
    notes = []
    if spec.has("subs") and p["count"] == "ITEMS":
        notes.append("In items, a task that takes units from a lot of a substitute counts the item of that lot and "
                     "not the item of its line (see Substitutes).")
    if spec.has("batching"):
        notes.append("Each task that joins a batch has a `PICK` event and a `PICKED` event of its own, so it counts "
                     "in begun, and its units count in units, like a task that the picker takes alone (see "
                     "Batching).")
    stops = stop_rules(spec)
    if stops:
        notes.append(f"When a picker stops a task before it finishes it, as a picker {and_list(stops, 'or')} does, "
                     "the task waits in the task queue again: its `PICK` event counts in begun of that picker, its "
                     "units count only for the picker that finishes it, and each time a picker begins it again, its "
                     "new `PICK` event counts in begun of that picker.")
    if spec.has("putaway"):
        notes.append("A putaway is not a task: its `PUTAWAY` and `STORED` events count in no field (see Putaway).")
    return " ".join(notes)


class PickerstatsDef(FeatureDef):
    NAME = "pickerstats"
    TITLE = "Picker statistics"
    ADDED = "The report now has a line per picker with its tasks, its units and its idle tally steps"

    def sample_params(self, spec, rnd):
        return {"count": rnd.choice(COUNTS), "run": rnd.choice(RUNS)}

    def param_changes(self, spec, p, rnd):
        count = "ITEMS" if p["count"] == "ORDERS" else "ORDERS"
        run = "BUSY" if p["run"] == "IDLE" else "IDLE"
        return [
            ParamChange("count", count, f"The `PICKS` lines now count the different {COUNTED[count]} of the tasks "
                                        "that each picker finished, instead of their different "
                                        f"{COUNTED[p['count']]}"),
            ParamChange("run", run, f"The longest field of the `PICKS` lines is now the longest run of tally steps "
                                    f"in which the picker was `{run}`, instead of `{p['run']}`"),
        ]

    def section(self, spec, p):
        meetings = meetings_text(spec, p)
        return "\n\n".join([
            f"The report has a line {line(p)} per picker, in picker order. In this line, begun is the number of "
            "`PICK` events of the picker, whatever became of their tasks later, units is the sum of the units of "
            "the tasks that the picker finished, the tasks of its `PICKED` events, and " + count_text(p) + ", 0 "
            "when it finished no task.",
            "In the tally step, when the busy ticks of the `BUSY` pickers grow, the simulator also looks at the "
            "state of every picker, so that it sees each picker in the state in which the busy ticks see it, before "
            "the rules that Ticks gives after the busy ticks in the tally step. The field idle is the number "
            "of tally steps in which the picker was `IDLE` at that moment. " + run_text(spec, p),
        ] + ([meetings] if meetings else []))

    def step_notes(self, spec, p):
        return {"TALLY": ["At the same moment as the busy ticks grow, the states of the pickers are counted for "
                          "their idle tally steps and their runs (see Picker statistics)."]}

    def report_lines(self, spec, p):
        return [f"The picker lines {line(p)}, one per picker, in picker order (see Picker statistics)."]
