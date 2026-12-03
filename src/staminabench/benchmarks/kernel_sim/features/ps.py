"""Process table (see engine/features/ps.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

ORDERS = ("CREATION", "URGENCY")
WHENS = ("COMMAND", "DISPATCH")


def order_text(order: str) -> str:
    if order == "CREATION":
        return "in the order in which the processes were created"
    return ("from the most urgent process to the least urgent one, and in the order in which the processes were "
            "created among equally urgent ones")


def when_text(when: str) -> str:
    return "when its command takes effect" if when == "COMMAND" else "after the dispatch step"


def snapshots_after_dispatch(spec) -> bool:
    snapshot = spec.params("snapshot")
    return snapshot is not None and snapshot["when"] == "DISPATCH"


class PsDef(FeatureDef):
    NAME = "ps"
    TITLE = "Process table"
    ADDED = "Workload files can now write the process table with the new command PS"

    def sample_params(self, spec, rnd):
        return {"order": rnd.choice(ORDERS), "when": rnd.choice(WHENS)}

    def param_changes(self, spec, p, rnd):
        order = "URGENCY" if p["order"] == "CREATION" else "CREATION"
        when = "DISPATCH" if p["when"] == "COMMAND" else "COMMAND"
        order_summary = ("The process table now lists the processes from the most urgent to the least urgent, "
                         "instead of in creation order" if order == "URGENCY" else
                         "The process table now lists the processes in creation order, instead of from the most "
                         "urgent to the least urgent")
        return [ParamChange("order", order, order_summary),
                ParamChange("when", when, f"The process table of a PS command is now written {when_text(when)}, "
                                          f"instead of {when_text(p['when'])}")]

    def section(self, spec, p):
        from staminabench.benchmarks.kernel_sim.describe import slice_keepers
        if p["when"] == "COMMAND":
            when = ("A PS command writes the process table when it takes effect in the commands step, after the "
                    "commands before it in the file.")
        else:
            after = ", and after the snapshots of the tick (see Snapshots)" if snapshots_after_dispatch(spec) else ""
            when = ("A PS command does nothing in the commands step. Its process table is written after the dispatch "
                    f"step of its tick, when the dispatch step has written all its events{after}. The process tables "
                    "of several PS commands of one tick are written one after another.")
        table = (f"{when} The process table is a group of event lines `PS <process> <state> <priority> <effective> "
                 f"<ran> <slice>`, one per process that has not terminated, {order_text(p['order'])}. When every "
                 "process that has been created has terminated, or no process has been created yet, the process "
                 "table is the single line `PS -`.")
        if p["order"] == "URGENCY":
            table += " The urgency is that of the effective priorities at the moment the table is written."
        fields = ("The fields give the process at the moment the table is written, and they are defined for a "
                  "process in every state that it can have before it terminates, also when it has never been "
                  "dispatched. The field state is the state of the process (see Processes). The field priority is "
                  "its priority, the one it got at its creation or by a later change, and the field effective is its "
                  "effective priority by all the rules of the Processes section.")
        if not spec.sliced():
            return "\n\n".join([table, fields + " The scheduling policy in force has no time slices, so that the "
                                                "fields ran and slice are both `-`."])
        keep = ("; for a process that keeps its time slice until it is next dispatched (see Scheduling policy), the "
                "ticks it had run in that time slice" if slice_keepers(spec) else "")
        slices = ("The field ran is the number of ticks that the process has run in its time slice, the number that "
                  "the completion step compares with the length of the time slice: for a `RUNNING` process, the "
                  f"ticks it has run in its current time slice{keep}; and 0 for every other process, which starts a "
                  "new time slice when it is next dispatched. The field slice is the length of the time slice of the "
                  "process: the length that the completion step would use if it checked at that moment whether the "
                  "process has run a whole time slice (see Scheduling policy). It is given for every process, also "
                  "one that is not on a CPU, and it follows every rule that sets the length at a check, with what "
                  "these rules depend on taken at that moment.")
        if spec.has("slices"):
            slices += (" With time slices by priority, for example, it depends on the effective priority of that "
                       "moment (see Time slices by priority).")
        if spec.has("forkslice"):
            slices += (" For a child with a share, the length is the one with the share until the dispatch at which "
                       "the child starts its second time slice, also while it is not on a CPU between its first and "
                       "its second time slice (see Time slices of children).")
        return "\n\n".join([table, fields, slices])

    def commands(self, spec, p):
        return ["`PS at=<tick>` writes the process table (see Process table)."]

    def events(self, spec, p):
        return [Event("PS", "process, state, priority, effective priority, ran, slice",
                      "A line of a process table, or `-` (see Process table).")]

    def step_notes(self, spec, p):
        if p["when"] == "COMMAND":
            return {}
        done = "When neither case applies any more" if spec.preempts() else "When it no longer applies"
        after = " and the snapshots have been written" if snapshots_after_dispatch(spec) else ""
        return {"DISPATCH": [f"{done}{after}, the process tables of the PS commands with `at=t` are written (see "
                             "Process table)."]}

    def extra_commands(self, gen, p, focus):
        last = max(tick for tick, _, _, _ in gen.spawns) + 12
        out = []
        for _ in range(gen.rnd.randint(2, 4) if focus else gen.rnd.randint(0, 1)):
            at = gen.rnd.randint(0, last)
            out.append((at, f"PS at={at}"))
        return out
