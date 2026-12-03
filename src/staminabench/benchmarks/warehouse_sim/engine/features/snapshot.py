"""Snapshots: a SNAPSHOT command writes the lots (with units on hand, or with free units), the waiting tasks in task
order (or the open orders with their units) and the pickers, either when it takes effect in the commands step or at
the end of the shipping step of its tick."""

from ..core_names import BUSY, lot_name, task_name
from ..feature import Feature


class Snapshot(Feature):
    NAME = "snapshot"
    COMMANDS = ("SNAPSHOT",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.written = 0  # snapshots written so far
        self.due = 0  # SNAPSHOT commands of this tick whose snapshots are written at the end of the shipping step

    def command(self, name, fields):
        if self.params["when"] == "COMMAND":
            self.write()
        else:
            self.due += 1

    def on_step(self, step):
        if step == "SHIPPING":
            for _ in range(self.due):
                self.write()
            self.due = 0

    def write(self):
        sim = self.sim
        self.written += 1
        sim.emit("SNAPSHOT", self.written)
        for lot in sim.lots:
            if (lot.qty if self.params["lots"] == "ONHAND" else lot.free()) > 0:
                sim.emit("STOCK", lot_name(lot), lot.item, lot.qty, lot.reserved)
        if self.params["show"] == "TASKS":
            for task in sorted(sim.waiting_tasks(), key=sim.core_task_key):
                sim.emit("QUEUE", task_name(task), task.order.name, task.line.item, task.units, lot_name(task.lot))
        else:
            for order in sim.open_orders():
                sim.emit("NEEDS", order.name, order.need(), order.alloc(), order.picked(), order.shipped())
        for picker in sim.pickers:
            if picker.state == BUSY:
                sim.emit("WORKER", picker.name, picker.state, task_name(picker.task), picker.left)
            else:
                sim.emit("WORKER", picker.name, picker.state, "-", 0)
