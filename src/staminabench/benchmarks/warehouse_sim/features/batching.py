"""Batching (see engine/features/batching.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import (after_picked, and_list, picking_droppers, units_text,
                                                         untakable_tasks)


def order_text(spec) -> str:
    if spec.tasks == "FIFO":
        return "in the order of their numbers, the smallest first"
    return ("in the order of the numbers of their orders, the smallest first, and the tasks of one order in the order "
            "of their numbers, the smallest first")


def same_text(p) -> str:
    return "from the same lot as the first task" if p["by"] == "LOT" else "of the same order as the first task"


class BatchingDef(FeatureDef):
    NAME = "batching"
    TITLE = "Batching"
    ADDED = "A picker that begins a task now takes other waiting tasks with it as a batch"

    def sample_params(self, spec, rnd):
        return {"by": rnd.choice(("LOT", "ORDER")), "max": rnd.randint(4, 8), "extra": rnd.choice(("TICK", "NONE"))}

    def param_changes(self, spec, p, rnd):
        by = "ORDER" if p["by"] == "LOT" else "LOT"
        extra = "NONE" if p["extra"] == "TICK" else "TICK"
        top = rnd.choice([v for v in range(4, 9) if v != p["max"]])
        return [
            ParamChange("by", by, "A batch now holds the tasks of one order" if by == "ORDER" else
                        "A batch now holds the tasks of one lot"),
            ParamChange("extra", extra, "A batch now takes no more ticks than its first task alone" if extra == "NONE"
                        else "A batch now takes 1 more tick for each task after its first"),
            ParamChange("max", top, f"The units of a batch are now at most {top}, instead of {p['max']}"),
        ]

    def section(self, spec, p):
        top = p["max"]
        join = [
            "Every time a picker takes a task from the task queue, it begins a batch, whose first task is that task. "
            "The units of a batch are the sum of the units of its tasks. Right after the `PICK` event of the first "
            f"task, the simulator goes through the other waiting tasks {same_text(p)}, {order_text(spec)}, and each "
            f"in turn joins the batch when the units of the batch with it are at most {top}; a task that does not "
            "fit is passed over, and the tasks after it are still tried. A first task of more than "
            f"{units_text(top)} forms a batch alone. For each task that joins, in the order in which they join, the "
            "simulator writes `PICK <picker> <task>`, and the task leaves the task queue and is being picked by the "
            "picker.",
        ]
        untakable = untakable_tasks(spec)
        if untakable:
            join.append("A task joins only when the picker may take it at that moment: a task that no picker may "
                        f"take, such as {and_list(untakable, 'or')}, does not join.")
        if spec.has("zones"):
            z = spec.params("zones")
            if z["mode"] == "FIXED" and z["help"] == "NO":
                join.append("A task joins only when the picker can take it: a picker that has a zone can take only "
                            "the tasks of its zone (see Zones).")
            else:
                join.append("The zones of the tasks do not keep a task from joining a batch.")
        one = ("those that the other sections give for one task whose units are the units of the whole batch (see "
               "Sizes)" if spec.has("sizes") else "those that the other sections give for its first task")
        ticks = (f"When the picker begins a batch, its remaining ticks are {one}"
                 + (", plus 1 for each other task of the batch." if p["extra"] == "TICK" else
                    ", whatever the number of other tasks in the batch."))
        finish = [
            "A picker finishes all the tasks of its batch together, in the completion step in which its remaining "
            "ticks reach 0: one after another in the order of their numbers, the smallest first, the simulator "
            "writes `PICKED <picker> <task>`, and the task's units leave its lot and become picked units of its line.",
        ]
        if spec.has("cancel") and spec.param("cancel", "picking") == "FINISH":
            finish.append("When such a task belongs to a cancelled order, its line gives back its picked units right "
                          "after the task's `PICKED` event, as Cancellations says.")
        back = after_picked(spec)
        finish.append("Each of these tasks counts as a task that the picker finished. The picker becomes `IDLE` after "
                      "the last of them, and what happens right after a picker finishes its task by the rules of "
                      f"other sections happens only after the last task of the batch: after its `PICKED` event{back}.")
        ends = []
        droppers = picking_droppers(spec)
        if droppers:
            ends.append(f"When a task of a batch is dropped (see {and_list(droppers)}), the picker stops the whole "
                        "batch: it becomes `IDLE`, and right after the drop, every other task of the batch waits in "
                        "the task queue again, with its number and its units, which stay reserved. Such a task that "
                        "belongs to the order whose tasks are being dropped is then a waiting task of that order, and "
                        "it is dropped too.")
        hand = []
        if spec.has("breaks") and spec.param("breaks", "mode") == "NOW":
            hand.append("a `BUSY` picker that goes on a break (see Breaks)")
        if spec.has("shifts") and spec.param("shifts", "busy") == "HANDBACK":
            hand.append("a `BUSY` picker whose shift ends (see Shifts)")
        if hand:
            ends.append("When " + " or ".join(hand) + " hands its task back, every task of its batch waits in the "
                        "task queue again in the same way, with its number and its units.")
        return "\n\n".join([" ".join(join), ticks, " ".join(finish)] + ([" ".join(ends)] if ends else []))

    def pick_rules(self, spec, p):
        return ["A picker can take other tasks together with the task that it takes, as a batch, and finish them "
                "together (see Batching)."]

    def picker_report_fields(self, spec, p):
        return ["`<joined>` is the number of tasks that joined its batches after a first task"]
