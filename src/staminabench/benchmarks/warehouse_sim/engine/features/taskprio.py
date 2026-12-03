"""Taskprio: the task order puts the waiting tasks of more urgent orders first, before the core task order; by a
parameter, among orders of equal rank, the tasks of the order with the most units first."""

from ..feature import Feature


class Taskprio(Feature):
    NAME = "taskprio"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.picks = {1: 0, 2: 0, 3: 0}  # PICK events by the priority of the task's order at that moment

    def rank(self, order):
        """ALL: priority 1, then 2, then 3; URGENT: priority 1, then 2 and 3 alike."""
        if self.params["levels"] == "URGENT":
            return 1 if order.prio == 1 else 2
        return order.prio

    def task_key(self, picker, task, key):
        """Part of the task order: the rules of task_order and task_first (rush, zones, aisles) come on top."""
        units = -task.order.units() if self.params["ties"] == "UNITS" else 0
        return (self.rank(task.order), units, key)

    def on_pick(self, picker, task):
        self.picks[task.order.prio] += 1

    def report(self):
        return [f"TASKPRIO {self.picks[1]} {self.picks[2]} {self.picks[3]}"]
