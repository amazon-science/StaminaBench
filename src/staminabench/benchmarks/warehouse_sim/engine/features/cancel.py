"""Cancel: a CANCEL command cancels an open (or held, see holds) order; its tasks and picked units are taken care
of."""

from ..core_names import CANCELLED, OPEN, PICKING, WAITING, lot_name
from ..feature import Feature
from .holds import HELD


class Cancel(Feature):
    NAME = "cancel"
    COMMANDS = ("CANCEL",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.cancelled = 0
        self.returned = 0  # picked units of cancelled orders that were restocked or scrapped

    def command(self, name, fields):
        order = self.sim.by_name.get(fields["name"])
        if order is None or order.state not in (OPEN, HELD):
            self.sim.emit("CANCEL_FAILED", fields["name"])
            return
        sim = self.sim
        sim.emit("CANCELLED", order.name)
        self.cancelled += 1
        sim.terminate(order, CANCELLED)
        for task in sim.tasks_of(order, (WAITING,)):
            sim.drop_task(task)
        if self.params["picking"] == "STOP":
            for task in sim.tasks_of(order, (PICKING,)):
                sim.drop_task(task)
        for line in order.lines:
            self.give_back(line)

    def give_back(self, line):
        """The picked units of a line of a cancelled order go back to stock as a new lot, or are scrapped."""
        units = line.picked
        if units == 0:
            return
        line.picked = 0
        self.returned += units
        if self.params["restock"] == "NEW":
            lot = self.sim.new_lot(line.item, units)
            self.sim.emit("RESTOCK", lot_name(lot), lot.item, units)

    def on_task_picked(self, task):
        if task.order.state == CANCELLED:
            self.give_back(task.line)

    def report(self):
        return [f"CANCELLED {self.cancelled} {self.returned}"]
