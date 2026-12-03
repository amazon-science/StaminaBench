"""Travel (see engine/features/travel.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange

AISLES = (3, 4, 5)


def cost_text(p) -> str:
    if p["cost"] == "DISTANCE":
        return ("its travel ticks are the distance between its aisle and the aisle of the task: the larger of the "
                "two aisle numbers minus the smaller one, and 0 when they are the same aisle. For example, a picker "
                "in aisle 1 that begins a task in aisle 3 has 2 travel ticks")
    return ("its travel ticks are 1 when the aisle of the task differs from its aisle, and 0 when it is the same "
            "aisle. For example, a picker in aisle 1 that begins a task in aisle 3 has 1 travel tick")


def aisle_examples(n: int) -> str:
    return ", ".join(f"L{k} in aisle {k}" for k in range(1, n + 1)) + f", L{n + 1} in aisle 1 again, and so on"


class TravelDef(FeatureDef):
    NAME = "travel"
    TITLE = "Aisles"
    ADDED = "Lots are now stored in aisles, and pickers travel between the aisles to pick their tasks"

    def sample_params(self, spec, rnd):
        return {"aisles": rnd.choice(AISLES), "cost": rnd.choice(("DISTANCE", "CHANGE")),
                "prefer": rnd.choice(("ORDER", "NEAREST"))}

    def param_changes(self, spec, p, rnd):
        aisles = rnd.choice([n for n in AISLES if n != p["aisles"]])
        cost = "CHANGE" if p["cost"] == "DISTANCE" else "DISTANCE"
        prefer = "NEAREST" if p["prefer"] == "ORDER" else "ORDER"
        return [
            ParamChange("aisles", aisles, f"The warehouse now has {aisles} aisles instead of {p['aisles']}"),
            ParamChange("cost", cost,
                        "A picker now travels 1 tick per aisle between its aisle and the aisle of its task"
                        if cost == "DISTANCE" else
                        "A picker now travels 1 tick whenever the aisle of its task differs from its own, however "
                        "far it is"),
            ParamChange("prefer", prefer,
                        "An idle picker now takes the nearest waiting task first" if prefer == "NEAREST" else
                        "An idle picker now takes waiting tasks in the task order, whatever their aisles"),
        ]

    def section(self, spec, p):
        n = p["aisles"]
        where = [
            f"The warehouse has {n} aisles, numbered from 1 to {n}. Lot Lk is stored in aisle ((k − 1) mod {n}) + 1, "
            f"whatever its item and however it was created: {aisle_examples(n)}. The aisle of a task is the aisle "
            "of its lot."]
        move = [
            "Every picker is in an aisle: at tick 0, every picker is in aisle 1. When a picker begins a task, it "
            f"travels to the aisle of the task: {cost_text(p)}. Its travel ticks are added to the remaining ticks "
            "with which it begins the task (see Picking), and from then on the picker is in the aisle of that task, "
            "until it begins another task. Nothing else moves a picker: it stays in its aisle when it finishes its "
            "task, when its task is stopped or dropped, and in every state."]
        if spec.has("batching"):
            move.append("A picker that begins a batch (see Batching) travels only to the aisle of the first task of "
                        "the batch: the tasks that join the batch add no travel ticks and do not move the picker, "
                        "whatever their aisles.")
        if spec.has("preempt"):
            move.append("A picker that is preempted (see Preemption) travels from the aisle of the task that it "
                        "stops to the aisle of the urgent task, and urgent tasks preempt pickers whatever their "
                        "aisles.")
        if spec.has("idlework"):
            move.append("A sweep does not move a picker (see Sweeps).")
        if p["prefer"] == "NEAREST":
            tasks = ("the tasks of the first group of Rush orders that holds a task that it could take (see Rush "
                     "orders)" if spec.has("rush") else "the waiting tasks that it could take")
            zone = ("the first by the zone that the picker prefers, when it prefers one (see Zones), and then "
                    if spec.has("zones") else "")
            choice = (f"When an `IDLE` picker takes a task in the picking step, it takes the nearest of {tasks}: the "
                      "task whose aisle has the smallest distance to the aisle of the picker, the larger of the two "
                      f"aisle numbers minus the smaller one, and among tasks as near, {zone}the first in the task "
                      "order.")
        else:
            choice = "Pickers take their tasks in the task order, whatever the aisles of the tasks."
        return "\n\n".join([" ".join(where), " ".join(move), choice])

    def task_rules(self, spec, p):
        if p["prefer"] == "NEAREST":
            return ["An `IDLE` picker takes the nearest waiting task first (see Aisles)."]
        return []

    def pick_rules(self, spec, p):
        return ["When a picker begins a task, its travel ticks are added to its remaining ticks (see Aisles)."]

    def picker_report_fields(self, spec, p):
        return ["`<travel>` is the sum of its travel ticks over all the tasks that it began, counting a task that it "
                "began again once more"]
