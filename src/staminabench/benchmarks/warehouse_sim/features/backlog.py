"""Backlog (see engine/features/backlog.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import units_text

COUNTS = ("TASKS", "UNITS")
ENDS = ("BELOW", "EMPTY")
SIZES = {"TASKS": "the number of waiting tasks", "UNITS": "the sum of the units of the waiting tasks"}


def limit_text(p) -> str:
    return f"{p['limit']} tasks" if p["count"] == "TASKS" else units_text(p["limit"])


def end_text(p) -> str:
    if p["end"] == "BELOW":
        return f"the size is smaller than {limit_text(p)}"
    return "the task queue is empty; a size that is smaller than the limit but not 0 does not end it"


def putaway_text(spec) -> str:
    if not spec.has("putaway"):
        return ""
    return (" Putaway tasks are not in the task queue (see Putaway): they count in no size and in none of the "
            "fields of `BACKLOG`.")


class BacklogDef(FeatureDef):
    NAME = "backlog"
    TITLE = "Backlog"
    ADDED = "Long task queues are now reported as backlogs"

    def sample_params(self, spec, rnd):
        return {"limit": rnd.randint(3, 6), "count": rnd.choice(COUNTS), "end": rnd.choice(ENDS)}

    def param_changes(self, spec, p, rnd):
        limit = rnd.choice([v for v in range(3, 7) if v != p["limit"]])
        count = "UNITS" if p["count"] == "TASKS" else "TASKS"
        end = "EMPTY" if p["end"] == "BELOW" else "BELOW"
        return [
            ParamChange("limit", limit, f"A backlog now begins when the size of the task queue is {limit} or more, "
                                        f"instead of {p['limit']} or more"),
            ParamChange("count", count, f"The size of the task queue is now {SIZES[count]}, instead of "
                                        f"{SIZES[p['count']]}"),
            ParamChange("end", end,
                        "Backlogs now end only when the task queue is empty, instead of when its size is smaller "
                        "than the limit" if end == "EMPTY" else
                        "Backlogs now end when the size of the task queue is smaller than the limit, instead of only "
                        "when the task queue is empty"),
        ]

    def section(self, spec, p):
        idle = ("An `AWAY` picker is not `IDLE` (see Breaks). " if spec.has("breaks") else "")
        return "\n\n".join([
            "In the tally step of every tick, at the point of the step that Ticks gives, after the waits and the "
            f"busy ticks have grown, the simulator measures the task queue. The size of the queue is {SIZES[p['count']]} at that moment; tasks "
            "that are being picked, finished or dropped are not in the queue." + putaway_text(spec),
            "A backlog is a stretch of consecutive tally steps. When no backlog is going on and the size is "
            f"{limit_text(p)} or more, a backlog begins at that tally step: the simulator writes `BACKLOG <tasks> "
            "<units> <idle>`, with the number of waiting tasks, the sum of their units and the number of pickers in "
            f"the state `IDLE` at that moment. {idle}A backlog that is going on ends at the first tally step after "
            f"the one at which it began at which {end_text(p)}. When it ends, the simulator writes `BACKLOG_END "
            "<ticks>`, where ticks is the number of tally steps of the backlog, those from the one at which it began "
            "to the one before the one at which it ended. After a backlog has ended, a new one can begin at a later "
            "tally step, by the same rule.",
        ])

    def events(self, spec, p):
        return [Event("BACKLOG", "tasks, units, idle", "A backlog of the task queue began (see Backlog)."),
                Event("BACKLOG_END", "ticks", "The backlog ended (see Backlog).")]

    def step_notes(self, spec, p):
        return {"TALLY": ["Then the task queue is measured (see Backlog)."]}

    def report_lines(self, spec, p):
        return ["`BACKLOGS <backlogs> <ticks> <largest> <tick>`, where backlogs is the number of `BACKLOG` events, "
                "ticks is the number of tally steps that belong to a backlog, also those of a backlog that has not "
                "ended at the end, largest is the largest size of the task queue that the simulator measured at a "
                "tally step of the run, at the point that Ticks gives, and tick is the first tick at whose tally step "
                "it measured that size. A run that ends at "
                "tick 0 has no tally step, and its line is `BACKLOGS 0 0 0 -` (see Backlog)."]

    def shape(self, gen, p, focus):
        """In focus, some orders come early, so that the task queue grows."""
        if not focus:
            return
        for o in gen.orders:
            if gen.chance(0.4):
                o.tick = min(o.tick, gen.rnd.randint(0, 3))
        gen.orders.sort(key=lambda o: o.tick)
