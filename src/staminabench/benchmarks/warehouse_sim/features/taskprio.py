"""Taskprio (see engine/features/taskprio.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import and_list


def core_order_text(spec) -> str:
    if spec.tasks == "FIFO":
        return "by their numbers, the smallest first"
    return ("by the numbers of their orders, the smallest first, and the tasks of one order by their numbers, the "
            "smallest first")


def levels_text(p) -> str:
    if p["levels"] == "ALL":
        return ("The task order puts the waiting tasks of more urgent orders first: the rank of a task is the priority "
                "of its order, and the tasks are ranked by it, those of orders of priority 1 first, then those of "
                "orders of priority 2, then those of orders of priority 3.")
    return ("The task order puts the waiting tasks of urgent orders first: the rank of a task is 1 when its order has "
            "priority 1, and 2 when its order has priority 2 or 3. The tasks are ranked by it, those of rank 1 "
            "first, so that the tasks of orders of priority 2 and of priority 3 are ranked alike.")


def ties_text(spec, p) -> str:
    core = core_order_text(spec)
    if p["ties"] == "CORE":
        return f"Among tasks of the same rank, the order `{spec.tasks}` of Picking decides: they are taken {core}."
    return ("Among tasks of the same rank, the tasks are ranked by the units of their orders, the most first, the "
            "units of an order being the units ordered of all its lines, whatever the state of the order and whatever "
            "units it has shipped or given back. Among tasks of the same rank "
            "whose orders have as many units, which includes the tasks of one order, the order "
            f"`{spec.tasks}` of Picking decides: they are taken {core}.")


def task_order_notes(spec) -> list:
    """How the task order meets the rules of other sections: in the section of the last of taskprio and affinity
    that is on."""
    names = [title for name, title in (("rush", "Rush orders"), ("travel", "Aisles"), ("zones", "Zones"))
             if spec.has(name) and (name != "travel" or spec.param("travel", "prefer") == "NEAREST")]
    whose = " of a picker" if spec.has("affinity") else ""
    notes = [f"The order that this section gives is the task order{whose} wherever a rule of this specification "
             "speaks of the task order."]
    if names:
        notes.append(f"The rules of {and_list(names)} on which task a picker takes first come before the task order, "
                     + ("as their sections say" if len(names) > 1 else "as its section says")
                     + ": the task order decides only among the tasks that these rules leave alike.")
    if spec.has("preempt"):
        notes.append("Urgent tasks preempt busy pickers in the order of their numbers, not in the task order (see "
                     "Preemption).")
    if spec.has("batching"):
        notes.append("The tasks that join a batch are tried in the order that Batching gives, not in the task order.")
    return notes


class TaskprioDef(FeatureDef):
    NAME = "taskprio"
    TITLE = "Task priorities"
    ADDED = "The task order now puts the tasks of more urgent orders first"

    def sample_params(self, spec, rnd):
        return {"levels": rnd.choice(("ALL", "URGENT")), "ties": rnd.choice(("CORE", "UNITS"))}

    def param_changes(self, spec, p, rnd):
        levels = "URGENT" if p["levels"] == "ALL" else "ALL"
        ties = "UNITS" if p["ties"] == "CORE" else "CORE"
        return [
            ParamChange("levels", levels,
                        "The task order now puts only the tasks of orders of priority 1 before the others, and ranks "
                        "the tasks of orders of priority 2 and 3 alike" if levels == "URGENT" else
                        "The task order now also puts the tasks of orders of priority 2 before those of orders of "
                        "priority 3"),
            ParamChange("ties", ties,
                        "Among tasks of the same rank, the task order now takes the tasks of the order with the most "
                        "units first" if ties == "UNITS" else
                        "Among tasks of the same rank, the task order now ignores the units of their orders"),
        ]

    def section(self, spec, p):
        what = "The priority and the units of an order are those" if p["ties"] == "UNITS" else \
            "The priority of an order is the one"
        rest = [f"{what} that it has when the picker takes a task, whatever the state of the order."]
        if spec.has("affinity"):
            rest.append("The affinity of a picker comes before these ranks (see Affinity).")
        else:
            rest += task_order_notes(spec)
        return "\n\n".join([levels_text(p) + " " + ties_text(spec, p), " ".join(rest)])

    def task_rules(self, spec, p):
        return [f"The task order ranks the tasks by the priorities of their orders before the order `{spec.tasks}` "
                "given above (see Task priorities)."]

    def report_lines(self, spec, p):
        also = [text for text, on in (("the `PICK` events of the tasks that join a batch (see Batching)",
                                       spec.has("batching")),
                                      ("those of urgent tasks that preempt a picker (see Preemption)",
                                       spec.has("preempt"))) if on]
        return ["`TASKPRIO <one> <two> <three>`, where one, two and three are the numbers of `PICK` events whose "
                "task belongs to an order of priority 1, 2 and 3 at the time of the event. Every `PICK` event counts"
                + (", also " + and_list(also) if also else "") + "."]

    def shape(self, gen, p, focus):
        """In focus, some orders come early and the priorities are mixed, so that tasks of every priority wait
        together."""
        if not focus:
            return
        for o in gen.orders:
            if gen.chance(0.4):
                o.tick = min(o.tick, gen.rnd.randint(0, 3))
            if gen.chance(0.5):
                o.prio = gen.rnd.choice((1, 2, 3))
        gen.orders.sort(key=lambda o: o.tick)
