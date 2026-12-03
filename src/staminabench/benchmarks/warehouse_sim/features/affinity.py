"""Affinity (see engine/features/affinity.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.features.taskprio import core_order_text, task_order_notes


def memory_text(p) -> str:
    if p["memory"] == "LAST":
        return ("The affinity order of a picker is the order of the last task that it finished, the task of its last "
                "`PICKED` event, whatever the state of that order now. A picker that has finished no task yet has no "
                "affinity order.")
    return ("Each picker keeps a list of affinity orders: the orders of all the tasks that it has finished, each "
            "order once, ranked by the last time the picker finished a task of that order, the most recent first, "
            "whatever the state of these orders now. At every `PICKED` event of the picker, the order of the task "
            "goes to the front of its list, or stays there. A picker that has finished no task yet has an empty "
            "list.")


def rank_text(p) -> str:
    if p["memory"] == "LAST":
        if p["mode"] == "STAY":
            return ("In the picking step, the task order of the picker puts the waiting tasks of its affinity order "
                    "before all the other tasks.")
        return ("In the picking step, the task order of the picker puts the waiting tasks of its affinity order after "
                "all the other tasks, so that it leaves them to the other pickers when it can.")
    if p["mode"] == "STAY":
        return ("In the picking step, the task order of the picker puts the waiting tasks of the orders of its list "
                "first: the tasks of the first order of the list, then those of the second order, and so on, and "
                "after them the tasks of the orders that are not in its list.")
    return ("In the picking step, the task order of the picker puts the waiting tasks of the orders of its list last, "
            "so that it leaves them to the other pickers when it can: first the tasks of the orders that are not in "
            "its list, then those of the last order of the list, then those of the order before it, and so on, and "
            "the tasks of the first order of the list last.")


def under_text(spec, p) -> str:
    """What ranks the tasks of one affinity order, and the other tasks."""
    if spec.has("taskprio"):
        where = "first" if p["mode"] == "STAY" else "last"
        return ("Affinity comes before the ranks of Task priorities: the tasks of an affinity order come "
                f"{where} whatever their priorities, and among the tasks of one affinity order, and among the other "
                "tasks, the rules of Task priorities decide.")
    return (f"Among the tasks of one affinity order, and among the other tasks, the order `{spec.tasks}` of Picking "
            f"decides: they are taken {core_order_text(spec)}.")


class AffinityDef(FeatureDef):
    NAME = "affinity"
    TITLE = "Affinity"
    ADDED = "The orders of the tasks that a picker finished now change which waiting task it takes first"

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(("STAY", "SPREAD")), "memory": rnd.choice(("LAST", "RECENT"))}

    def param_changes(self, spec, p, rnd):
        mode = "SPREAD" if p["mode"] == "STAY" else "STAY"
        memory = "RECENT" if p["memory"] == "LAST" else "LAST"
        return [
            ParamChange("mode", mode,
                        "A picker now takes the waiting tasks of its affinity orders after the other tasks"
                        if mode == "SPREAD" else
                        "A picker now takes the waiting tasks of its affinity orders before the other tasks"),
            ParamChange("memory", memory,
                        "A picker now keeps as affinity orders the orders of all the tasks that it has finished, the "
                        "most recent first" if memory == "RECENT" else
                        "A picker now keeps as affinity order only the order of the last task that it finished"),
        ]

    def section(self, spec, p):
        rank = [memory_text(p), rank_text(p), under_text(spec, p)] + task_order_notes(spec)
        notes = []
        if spec.has("batching"):
            notes.append("When a picker finishes a batch, its `PICKED` events come one after another in the order of "
                         "their tasks' numbers (see Batching), so that the last of them, the task with the largest "
                         "number, is the last task that it finished.")
        notes.append("A picker's same picks are its `PICK` events whose task belongs to the order of the last task "
                     "that the picker finished before that event; a picker that has finished no task yet has none.")
        return "\n\n".join([" ".join(rank), " ".join(notes)])

    def task_rules(self, spec, p):
        where = "before" if p["mode"] == "STAY" else "after"
        orders = "its affinity orders" if p["memory"] == "RECENT" else "its affinity order"
        return [f"The task order of a picker puts the waiting tasks of {orders} {where} the other tasks "
                "(see Affinity)."]

    def picker_report_fields(self, spec, p):
        return ["`<same>` is the number of its same picks (see Affinity)"]

    def shape(self, gen, p, focus):
        """In focus, orders have more lines, some orders come early and some receipts arrive in two parts, so that
        orders have several waiting tasks, created at different ticks."""
        from staminabench.benchmarks.warehouse_sim.sessions import ReceiveCmd  # here, as sessions imports the features
        if not focus:
            return
        for o in gen.orders:
            if gen.chance(0.4):
                o.tick = min(o.tick, gen.rnd.randint(0, 3))
            free = [i for i in gen.items if all(i != x for x, _ in o.lines)]
            if free and len(o.lines) < 3 and gen.chance(0.6):
                o.lines.append((gen.rnd.choice(free), gen.rnd.randint(1, 5)))
        gen.orders.sort(key=lambda o: o.tick)
        for r in list(gen.receipts):
            if r.qty >= 4 and gen.chance(0.6):
                part = r.qty // 2
                r.qty -= part
                gen.receipts.append(ReceiveCmd(min(26, r.tick + gen.rnd.randint(1, 4)), r.item, part))
        gen.receipts.sort(key=lambda r: r.tick)
