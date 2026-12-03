"""Task log (see engine/features/tasklog.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list

ORDERS = ("NUMBER", "ORDER")
TIMES = ("TICK", "SPAN")
LINE = "`TASK <task> <order> <lot> <units> <state> <created> <began> <ended> <picker> <picks>`"


def times_text(p) -> str:
    if p["times"] == "TICK":
        return "The fields created, began and ended are written as ticks of the run."
    return ("The field created is written as a tick of the run, but the fields began and ended are written as the "
            "number of ticks from the tick of the task's `ALLOC` event to their tick: a task created at tick 4 and "
            "begun at tick 6 has a began of 2, and a task that is begun at the tick at which it is created has a "
            "began of 0. A field of something that did not happen is `-` all the same.")


def order_text(p) -> str:
    if p["order"] == "NUMBER":
        return "The lines come in the order of the task numbers, the smallest first."
    return ("The lines come in the order of the numbers of the orders of the tasks, the smallest first, and the "
            "lines of the tasks of one order in the order of the task numbers, the smallest first.")


def drop_rules(spec) -> list:
    rules = []
    if spec.has("cancel"):
        if spec.param("cancel", "picking") == "STOP":
            rules.append("the waiting tasks and the tasks being picked of an order that is cancelled, at the tick of "
                         "its `CANCELLED` event (see Cancellations)")
        else:
            rules.append("the waiting tasks of an order that is cancelled, at the tick of its `CANCELLED` event, "
                         "but not its tasks that are being picked (see Cancellations)")
    if spec.has("amend") and spec.param("amend", "cut") == "DROP":
        rules.append("the waiting tasks that an amend drops, at the tick of its AMEND command (see Amendments)")
    if spec.has("holds") and spec.param("holds", "tasks") == "DROP":
        rules.append("the waiting tasks of an order that is put on hold, at the tick of its `HELD` event (see Holds)")
    if spec.has("due") and spec.param("due", "late") == "CLOSE":
        rules.append("the waiting tasks and the tasks being picked of a late order that closes, at the tick of its "
                     "`CLOSED` event (see Due ticks)")
    if spec.has("expiry") and spec.param("expiry", "waiting") == "DROP":
        rules.append("the waiting tasks of a lot that expires, at the tick at which it expires (see Expiry)")
    if spec.has("damage") and spec.param("damage", "short") == "DROP":
        rules.append("the waiting tasks that a DAMAGE command drops, at the tick of the command (see Damage)")
    if spec.has("locks") and spec.param("locks", "waiting") == "DROP":
        rules.append("the waiting tasks of a lot that is locked, at the tick of its `LOCKED` event (see Locks)")
    if spec.has("recall") and spec.param("recall", "waiting") == "DROP":
        rules.append("the waiting tasks of a lot that is recalled, at the tick of its RECALL command (see Recall)")
    if spec.has("merge") and spec.param("merge", "tasks") == "DROP":
        rules.append("the waiting tasks of the lots that a merge merges, at the tick of its MERGE command (see "
                     "Merges)")
    if spec.has("reprio") and spec.param("reprio", "down") == "DROP":
        rules.append("the waiting tasks of an order that a PRIO command makes less urgent, at the tick of its `PRIO` "
                     "event (see Priority changes)")
    if spec.has("stale"):
        rules.append("a task that goes stale, at the tick of its `STALE` event, in the tally step (see Stale tasks)")
    return rules


def drops_picking(spec) -> bool:
    """Whether a rule can drop a task that is being picked."""
    return ((spec.has("cancel") and spec.param("cancel", "picking") == "STOP")
            or (spec.has("due") and spec.param("due", "late") == "CLOSE"))


def stop_rules(spec) -> list:
    """The pickers that stop a task that they began, so that it waits in the task queue again."""
    rules = []
    if spec.has("breaks") and spec.param("breaks", "mode") == "NOW":
        rules.append("that goes on a break (see Breaks)")
    if spec.has("shifts") and spec.param("shifts", "busy") == "HANDBACK":
        rules.append("that goes off duty (see Shifts)")
    if spec.has("preempt"):
        rules.append("that is preempted (see Preemption)")
    if spec.has("outage") and spec.param("outage", "busy") == "HANDBACK":
        rules.append("that hands its task back when an outage begins (see Outage)")
    if spec.has("batching") and (rules or drops_picking(spec)):  # a batch stops only by one of these rules
        rules.append("whose batch stops (see Batching)")
    return rules


def begun_drop_text(spec) -> str:
    """The cases in which a task that a picker began is dropped, for the sentence on the ended of a dropped task."""
    cases = []
    if drops_picking(spec):
        cases.append("a task that a picker was picking when it was dropped")
    if stop_rules(spec):
        cases.append("a task that a picker began and that waited in the task queue again before it was dropped")
    return ", also for " + and_list(cases, "and for") if cases else ""


def meetings_text(spec) -> str:
    notes = []
    drops = drop_rules(spec)
    if drops:
        notes.append("These rules drop tasks, each at the tick given: " + "; ".join(drops) + ". A dropped task is "
                     "`DROPPED` from then on, and its ended is the tick at which it was dropped"
                     + begun_drop_text(spec) + ".")
    stops = stop_rules(spec)
    if stops:
        notes.append(f"When a picker stops a task before it finishes it, as a picker {and_list(stops, 'or')} "
                     "does, the task waits in the task queue again: it is `WAITING`, with no ended, until a picker "
                     "begins it again. Each time a picker begins it, a `PICK` event is written, so that began stays "
                     "the tick of the first of them, picks counts all of them, and picker is the picker of the last "
                     "of them.")
    if spec.has("batching"):
        notes.append("Each task that joins a batch has a `PICK` event of its own, with the picker of the batch, and "
                     "each task of a batch is finished with a `PICKED` event of its own (see Batching).")
    if spec.has("checks"):
        notes.append("A task that is checked is being picked until its check ends: it is `PICKING` during the check, "
                     "and its ended is the tick of its `PICKED` event after the check (see Checks).")
    if spec.has("splitpick"):
        notes.append("Each piece of a take that is split is a task, with a line of its own (see Split tasks).")
    if spec.has("putaway"):
        notes.append("A putaway task is not a task of this section, and it has no line (see Putaway).")
    return " ".join(notes)


class TasklogDef(FeatureDef):
    NAME = "tasklog"
    TITLE = "Task log"
    ADDED = "The report now has a line per task with its state and the ticks of its life"

    def sample_params(self, spec, rnd):
        return {"order": rnd.choice(ORDERS), "times": rnd.choice(TIMES)}

    def param_changes(self, spec, p, rnd):
        order = "ORDER" if p["order"] == "NUMBER" else "NUMBER"
        times = "SPAN" if p["times"] == "TICK" else "TICK"
        return [
            ParamChange("order", order,
                        "The `TASK` lines of the report now come by the numbers of the orders of their tasks, then "
                        "by task number, instead of by task number only" if order == "ORDER" else
                        "The `TASK` lines of the report now come by task number only, instead of by the numbers of "
                        "the orders of their tasks first"),
            ParamChange("times", times,
                        "The began and ended fields of the `TASK` lines are now counted from the tick at which the "
                        "task was created, instead of being ticks of the run" if times == "SPAN" else
                        "The began and ended fields of the `TASK` lines are now ticks of the run, instead of being "
                        "counted from the tick at which the task was created"),
        ]

    def section(self, spec, p):
        meetings = meetings_text(spec)
        return "\n\n".join([
            f"The report has a line {LINE} per task of the run: every task that an `ALLOC` event created, whatever "
            "became of it. In this line, order is the order of the task, lot the lot that it takes its units from "
            "and units its units. The state is the state of the task at the end: `WAITING` when it waits in the task "
            "queue, `PICKING` when a picker is picking it, `PICKED` when a picker finished it, and `DROPPED` when it "
            "was dropped.",
            "The field created is the tick of the task's `ALLOC` event, began the tick of its first `PICK` event, "
            "and ended the tick at which it was finished, the tick of its `PICKED` event, or the tick at which it "
            "was dropped. The field began is `-` when the task has no `PICK` event, and ended is `-` when the task is "
            "waiting or being picked at the end. The field picker is the picker of its last `PICK` event, `-` when "
            "it has none, and picks is the number of its `PICK` events, 0 when it has none.",
            times_text(p) + " " + order_text(p),
        ] + ([meetings] if meetings else []))

    def report_lines(self, spec, p):
        return [f"The task lines {LINE}, one per task, in the order that Task log gives (see Task log)."]
