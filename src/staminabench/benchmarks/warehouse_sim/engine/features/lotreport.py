"""Lot report: at the end, a LOT line per lot (every lot, or only those with units on hand), in lot number order or by
item, with its creation tick and units, its units on hand and reserved, the tasks created from it, the orders of
those tasks and the units of those tasks that were picked. The tasks are read from the task list at the end, so that
every way of finishing a task counts."""

from ..core_names import DONE, lot_name
from ..feature import Feature


class Lotreport(Feature):
    NAME = "lotreport"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.units = {}  # lot -> its units on hand when it was created

    def on_new_lot(self, lot):
        self.units[lot] = lot.qty

    def line(self, lot):
        tasks = [task for task in self.sim.tasks if task.lot is lot]
        orders = {task.order for task in tasks}
        picked = sum(task.units for task in tasks if task.state == DONE)
        return (f"LOT {lot_name(lot)} {lot.item} {lot.received} {self.units[lot]} {lot.qty} {lot.reserved} "
                f"{len(tasks)} {len(orders)} {picked}")

    def report(self):
        lots = list(self.sim.lots)
        if self.params["order"] == "ITEM":
            lots.sort(key=lambda lot: (lot.item, lot.number))
        if self.params["which"] == "ONHAND":
            lots = [lot for lot in lots if lot.qty > 0]
        return [self.line(lot) for lot in lots]
