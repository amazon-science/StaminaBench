"""Maintenance (see engine/features/maintenance.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import ticks_text

EVERY = (3, 4, 5)
TICKS = (1, 2, 3)


class MaintenanceDef(FeatureDef):
    NAME = "maintenance"
    TITLE = "Maintenance"
    ADDED = "Machines now need a maintenance after a number of starts, in which they take no job"

    def sample_params(self, spec, rnd):
        return {"every": rnd.choice(EVERY), "ticks": rnd.choice(TICKS), "clear": rnd.random() < 0.5}

    def param_changes(self, spec, p, rnd):
        every = rnd.choice([v for v in EVERY if v != p["every"]])
        ticks = rnd.choice([v for v in TICKS if v != p["ticks"]])
        changes = [
            ParamChange("every", every, f"A machine is now due for maintenance after {every} starts instead of "
                                        f"{p['every']}"),
            ParamChange("ticks", ticks, f"A maintenance now takes {ticks_text(ticks)} instead of "
                                        f"{ticks_text(p['ticks'])}"),
        ]
        if spec.has("setups"):
            changes.append(ParamChange("clear", not p["clear"],
                                       "A machine now keeps its family through a maintenance" if p["clear"] else
                                       "A machine now loses its family when it begins a maintenance"))
        return changes

    def section(self, spec, p):
        every, ticks = p["every"], p["ticks"]
        parts = [
            "Every machine has a count of starts since its last maintenance. The count is 0 at tick 0, every "
            "`START` event on the machine adds 1 to it, and it goes back to 0 when the machine begins a maintenance. "
            f"A machine whose count is at least {every} is due for maintenance.",
            "At the start of the dispatch step of tick t, before the first station is served, two things happen in "
            "this order. First, every maintenance that ends at tick t ends, in machine order: the simulator writes "
            "`MAINT_END <machine>`. Then every machine that holds no job, is due for maintenance and is not in "
            "maintenance begins a maintenance, in machine order: the simulator writes `MAINT_START <machine>`, the "
            f"count of the machine goes back to 0, and the maintenance ends at tick t + {ticks}, at the same point "
            f"of the dispatch step of that tick. A maintenance thus takes the dispatch steps of {ticks_text(ticks)}.",
            "A machine in maintenance holds no job and takes no job: in the dispatch step it does not count as idle, "
            "so that no job starts on it. A machine that is due for maintenance but holds a job goes on processing "
            "that job, and it begins its maintenance at the first dispatch step at whose start it holds no job.",
        ]
        if spec.preempts():
            parts[-1] += (" A preemption does not leave a machine without a job: the preempting job starts on it at "
                          "once, so a machine that is due stays due, and its count goes on growing.")
        parts.append("A maintenance does not keep the simulation going: the end check does not wait for it, and a "
                     "maintenance that has not ended when the simulation ends has no `MAINT_END` event.")
        if spec.has("setups"):
            parts.append("When a machine begins a maintenance, it loses its family (see Setups): it has no family "
                         "until the next job starts an operation on it." if p["clear"] else
                         "A maintenance does not change the family of the machine (see Setups).")
        if spec.has("breakdowns"):
            parts.append("Breakdowns and maintenance do not affect each other (see Breakdowns): a machine that is "
                         "down begins and ends maintenance by the same rules as a machine that is up, a DOWN or UP "
                         "command does not change the count of starts or a maintenance, and a machine takes a job "
                         "only when it is up and not in maintenance.")
        return "\n\n".join(parts)

    def events(self, spec, p):
        return [Event("MAINT_START", "machine", "The machine began a maintenance."),
                Event("MAINT_END", "machine", "The maintenance of the machine ended.")]

    def step_notes(self, spec, p):
        dispatch = ["Before the first station is served, maintenances end and begin, and a machine in maintenance "
                    "does not count as idle in this step, so that no job starts on it (see Maintenance)."]
        if spec.machine_pick == "IDLE":
            dispatch.append("For the machine that has been idle the longest, the end of a maintenance counts as if "
                            "the last job of the machine left it at the tick at which the maintenance ended (see "
                            "Maintenance).")
        return {"DISPATCH": dispatch}

    def report_lines(self, spec, p):
        return ["A line per machine, in machine order: `MAINTENANCE <machine> <count> <maintenances>`, where count is "
                "the count of starts of the machine at the end and maintenances is the number of `MAINT_START` "
                "events on it."]
