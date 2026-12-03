"""Affinity: a picker takes the waiting tasks of the order of the last task it finished (by a parameter: of the
orders of all the tasks it finished, the most recent first) before the other tasks of the task order, or, by a
parameter, after them."""

from ..feature import Feature


class Affinity(Feature):
    NAME = "affinity"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.recent = {p: [] for p in sim.pickers}  # the orders of the tasks the picker finished, the latest first
        self.same = {p: 0 for p in sim.pickers}  # PICK events of a task of the order of its last finished task

    def preferred(self, picker):
        orders = self.recent[picker]
        return orders if self.params["memory"] == "RECENT" else orders[:1]

    def task_key(self, picker, task, key):
        """Part of the task order, before task priorities (registry order: taskprio wraps the key first). STAY: the
        affinity orders first, the most recent first; SPREAD: last, the most recent last."""
        orders = self.preferred(picker)
        if self.params["mode"] == "STAY":
            return (orders.index(task.order) if task.order in orders else len(orders), key)
        return (len(orders) - orders.index(task.order) if task.order in orders else 0, key)

    def on_pick(self, picker, task):
        if self.recent[picker] and self.recent[picker][0] is task.order:
            self.same[picker] += 1

    def on_task_picked(self, task):
        orders = self.recent[task.picker]
        if task.order in orders:
            orders.remove(task.order)
        orders.insert(0, task.order)

    def picker_fields(self, picker):
        return [self.same[picker]]
