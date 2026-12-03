"""Small text helpers shared by the core sections (describe.py) and the features' texts."""

from typing import List


def and_list(items: List[str], word: str = "and") -> str:
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + f" {word} " + items[-1]


def quoted(items) -> List[str]:
    return [f"`{i}`" for i in items]


def ticks_text(n: int) -> str:
    return "1 tick" if n == 1 else f"{n} ticks"


def units_text(n: int) -> str:
    return "1 unit" if n == 1 else f"{n} units"


def untakable_tasks(spec) -> List[str]:
    """The waiting tasks that no picker may take by the rules of some features (their `can_take` hooks)."""
    tasks = []
    if spec.has("holds"):
        tasks.append("a task of an order in the state `HELD` (see Holds)")
    if spec.has("locks") and spec.param("locks", "waiting") == "FREEZE":
        tasks.append("a task of a locked lot (see Locks)")
    if spec.has("counts") and spec.param("counts", "mode") != "LOTS":
        tasks.append("a task of an item that is being counted (see Counts)")
    if spec.has("inbound"):
        tasks.append("a task of an expected lot (see Inbound)")
    return tasks


def requeued_tasks(spec) -> List[str]:
    """The tasks that a picker was picking and that wait in the task queue again by the rules of some features (the
    features that call `requeue` or put a batch back)."""
    tasks = []
    if spec.has("breaks") and spec.param("breaks", "mode") == "NOW":
        tasks.append("a task that a picker stops when it is sent on a break (see Breaks)")
    if spec.has("preempt"):
        tasks.append("a task that a picker stops when it is preempted (see Preemption)")
    if spec.has("outage") and spec.param("outage", "busy") == "HANDBACK":
        tasks.append("a task that a picker hands back when an outage begins (see Outage)")
    if spec.has("shifts") and spec.param("shifts", "busy") == "HANDBACK":
        tasks.append("a task that a picker hands back when its shift ends (see Shifts)")
    if spec.has("batching") and spec.has("cancel") and spec.param("cancel", "picking") == "STOP":
        tasks.append("a task of a batch that a cancellation stops (see Batching)")
    return tasks


def picking_droppers(spec) -> List[str]:
    """The sections whose rules can drop a task that is being picked."""
    titles = []
    if spec.has("cancel") and spec.param("cancel", "picking") == "STOP":
        titles.append("Cancellations")
    if spec.has("due") and spec.param("due", "late") == "CLOSE":
        titles.append("Due ticks")
    return titles


def dropped_picker_pointer(spec) -> str:
    """The sentence that points from a rule that drops tasks being picked to the sections that say more about their
    pickers, or "" when there is none."""
    cases = []
    if spec.has("batching"):
        cases.append("the other tasks of its batch wait in the task queue again (see Batching)")
    shifts = spec.params("shifts")
    if shifts is not None and (shifts["busy"] == "FINISH" or spec.has("idlework")):
        cases.append("a picker whose going off duty is pending goes off duty at once (see Shifts)")
    if not cases:
        return ""
    return " When a task that is being picked is dropped, " + and_list(cases) + "."


def lots_kept_out(spec) -> bool:
    """Whether a rule in force keeps a line from using a lot that has free units (a feature's `usable` hook): its
    sentence of the Allocation section says that a line may not take units from the lot, or of its item."""
    return (any(spec.has(name) for name in ("expiry", "fefo", "quarantine", "putaway", "locks", "noskip", "recall"))
            or (spec.has("counts") and spec.param("counts", "mode") != "TASKS")
            or (spec.has("inbound") and spec.param("inbound", "who") == "URGENT")
            or (spec.has("stale") and spec.param("stale", "retake") == "OTHER")
            or (spec.has("quotas") and spec.param("quotas", "mode") == "SOFT"))


def lots_offer_fewer(spec) -> bool:
    """Whether a rule in force makes a lot offer a line fewer units than its free units (a feature's `offer` hook):
    its sentence of the Allocation section says that a lot offers a line fewer units, or at most some units."""
    return (spec.has("safety") or spec.has("reserve")
            or (spec.has("quotas") and spec.param("quotas", "mode") == "HARD"))


def lot_kinds_text(spec) -> str:
    """The sentences of the Allocation section that tell the two kinds of rules on the lots of a line apart: a rule
    that keeps a lot out of the lots that the line can take units from, and a rule that leaves the lot among them
    with a smaller offer; "" when no such rule is in force."""
    texts = []
    if lots_kept_out(spec):
        texts.append("A lot that a rule below says that a line may not take units from, or a lot of an item that a "
                     "rule below says that a line may not take units of, is not one of the lots that the line can "
                     "take units from, whatever its free units: it offers the line no unit, and the lot policy does "
                     "not rank it for the line.")
    if lots_offer_fewer(spec):
        texts.append("A lot that a rule below says offers a line fewer units than its free units, or none, is still "
                     "one of the lots that the line can take units from: the lot policy ranks it like the other "
                     "lots, and the line takes from it only the units that it offers.")
    return "".join(" " + t for t in texts)


def after_picked(spec) -> str:
    """", and after ...": what other sections do right after the `PICKED` event of a task, before the events that come
    right after a picker finishes its task (a pending break, a pending going off duty), or "" when nothing."""
    after = []
    if spec.has("cancel") and spec.param("cancel", "picking") == "FINISH":
        after.append("after its line gave the units back when the task belongs to a cancelled order (see "
                     "Cancellations)")
    if spec.has("recall") and spec.param("recall", "finished") != "KEEP":
        after.append("after the `RECALLED` event of the task when its lot is recalled (see Recall)")
    return ", and " + and_list(after) if after else ""
