"""Travel: lots are stored in aisles, and a picker that begins a task travels from its aisle to the aisle of the
task's lot, which adds ticks to the task; by a parameter, pickers prefer the nearest waiting task."""

from ..feature import Feature


class Travel(Feature):
    NAME = "travel"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.aisle = {p: 1 for p in sim.pickers}  # every picker starts at aisle 1, the dock
        self.travel = {p: 0 for p in sim.pickers}  # travel ticks of the tasks it began

    def aisle_of(self, task):
        return (task.lot.number - 1) % self.params["aisles"] + 1

    def distance(self, picker, task):
        return abs(self.aisle[picker] - self.aisle_of(task))

    def cost(self, picker, task):
        d = self.distance(picker, task)
        return d if self.params["cost"] == "DISTANCE" else min(d, 1)

    def task_order(self, tasks, picker):
        if self.params["prefer"] == "NEAREST":
            return sorted(tasks, key=lambda task: self.distance(picker, task))
        return tasks

    def pick_ticks(self, picker, task, ticks):
        """`picker` begins `task`: it travels to the task's aisle here, where its travel ticks are added."""
        cost = self.cost(picker, task)
        self.travel[picker] += cost
        self.aisle[picker] = self.aisle_of(task)
        return ticks + cost

    def picker_fields(self, picker):
        return [self.travel[picker]]
