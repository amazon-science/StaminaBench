"""Recall: a RECALL command recalls the lots of an item: their waiting tasks are dropped (DROP) or stay (KEEP), their
free units are scrapped and they offer nothing from then on; the units of their tasks that pickers finish later are
scrapped (SCRAP) or picked as usual (KEEP)."""

from ..core_names import CANCELLED, WAITING, task_name
from ..feature import Feature


class Recall(Feature):
    NAME = "recall"
    COMMANDS = ("RECALL",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.recalled = set()
        self.recalls = 0  # RECALL events
        self.lots = 0  # lots recalled
        self.scrapped = 0  # units scrapped at the recalls and by RECALLED events
        self.scrapped_tasks = set()  # the finished tasks whose units a RECALLED event scrapped

    def command(self, name, fields):
        sim = self.sim
        inbound = sim.feature("inbound")
        lots = [lot for lot in sim.lots_of(fields["item"])
                if lot not in self.recalled and (inbound is None or lot not in inbound.expected)]
        if not lots:
            sim.emit("RECALL_FAILED", fields["item"])
            return
        units = 0
        for lot in lots:
            self.recalled.add(lot)
            if self.params["waiting"] == "DROP":
                for task in sim.tasks:
                    if task.lot is lot and task.state == WAITING:
                        sim.drop_task(task)
            free = lot.free()
            lot.qty -= free
            units += free
        self.unhold(lots)
        self.recalls += 1
        self.lots += len(lots)
        self.scrapped += units
        sim.emit("RECALL", fields["item"], len(lots), units)

    def unhold(self, lots):
        """The units that the recalled lots held for reservations were scrapped with their free units."""
        reserve = self.sim.feature("reserve")
        if reserve is None:
            return
        for r in reserve.reservations:
            for lot in lots:
                r.held.pop(lot, None)
        reserve.reservations = [r for r in reserve.reservations if r.held]

    def usable(self, lot, line):
        return lot not in self.recalled

    def on_task_picked(self, task):
        # A cancelled order's line gave the units back already (see cancel, which comes first).
        if task.lot not in self.recalled or self.params["finished"] == "KEEP" or task.order.state == CANCELLED:
            return
        task.line.picked -= task.units
        self.scrapped += task.units
        self.scrapped_tasks.add(task)
        self.sim.emit("RECALLED", task_name(task), task.units)

    def report(self):
        return [f"RECALLS {self.recalls} {self.lots} {self.scrapped}"]
