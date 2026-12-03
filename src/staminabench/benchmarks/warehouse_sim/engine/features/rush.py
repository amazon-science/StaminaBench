"""Rush: a RUSH command rushes an open order: rushed orders come first in every allocation step, and pickers take
their waiting tasks first, on top of every other rule that orders the orders of the step or the waiting tasks."""

from ..core_names import OPEN
from ..feature import Feature


class Rush(Feature):
    NAME = "rush"
    COMMANDS = ("RUSH",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.rushed = {}  # order -> its place among the rushed orders, from 1

    def command(self, name, fields):
        order = self.sim.by_name.get(fields["name"])
        if order is None or order.state != OPEN or order in self.rushed:
            self.sim.emit("RUSH_FAILED", fields["name"])
            return
        self.rushed[order] = len(self.rushed) + 1
        self.sim.emit("RUSHED", order.name)

    def first(self, order):
        """The sort key that puts the rushed orders first: by COMMAND, in the order in which they were rushed."""
        if order not in self.rushed:
            return (1, 0)
        return (0, self.rushed[order] if self.params["among"] == "COMMAND" else 0)

    def order_first(self, order):
        """On top of every other rule on the order of the allocation step (top-ups included)."""
        return self.first(order)

    def task_first(self, task):
        """On top of every other rule on the task order (zones and aisles included)."""
        return self.first(task.order)

    def order_fields(self, order):
        return [1 if order in self.rushed else 0]
