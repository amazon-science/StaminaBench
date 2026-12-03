"""Item statistics: at the end, a FLOW line per item with its received units (RECEIVE events), its added units (lots
that other rules created, and units that sweeps found), its allocated, picked and shipped units, its scrapped units
(expiry, failed quarantine, damage, recalls, scrapped picked units of cancelled orders) and its number of lots (all,
or with units on hand); in alphabetical order or by shipped units."""

from ..core_names import CANCELLED
from ..feature import Feature

SCRAP_EVENTS = ("EXPIRE", "FAILED", "DAMAGED")  # events `<lot> <units>` of units taken off the units on hand of a lot


class Itemstats(Feature):
    NAME = "itemstats"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.created = {}  # lot -> its units on hand when it was created
        self.received = set()  # lots that RECEIVE commands created
        self.allocated = {}  # item -> units of ALLOC events of its lots
        self.picked = {}  # item -> units of the finished tasks of its lots
        self.scrapped = {}  # item -> scrapped picked units of lines of cancelled orders

    def add(self, counts, item, units):
        counts[item] = counts.get(item, 0) + units

    def on_new_lot(self, lot):
        self.created[lot] = lot.qty

    def on_receive(self, lot, fields):
        self.received.add(lot)

    def on_alloc(self, task):
        self.add(self.allocated, task.lot.item, task.units)

    def scraps(self):
        cancel = self.sim.feature("cancel")
        return cancel is not None and cancel.params["restock"] == "SCRAP"

    def on_terminate(self, order):
        """A cancelled order gives back its picked units after its termination: count them now, when they scrap."""
        if order.state == CANCELLED and self.scraps():
            for line in order.lines:
                self.add(self.scrapped, line.item, line.picked)

    def on_task_picked(self, task):
        self.add(self.picked, task.lot.item, task.units)
        if task.order.state == CANCELLED and self.scraps():  # Cancellations gave the units back just before
            self.add(self.scrapped, task.line.item, task.units)

    def event_counts(self):
        """item -> units scrapped by the events of SCRAP_EVENTS, and item -> units found by sweeps."""
        scrapped, found = {}, {}
        for event in self.sim.events:
            parts = event.split()
            if parts[1] in SCRAP_EVENTS:
                self.add(scrapped, self.sim.lots[int(parts[2][1:]) - 1].item, int(parts[3]))
            elif parts[1] == "RECALL":  # `RECALL <item> <lots> <units>`
                self.add(scrapped, parts[2], int(parts[4]))
            elif parts[1] == "RECALLED":  # `RECALLED <task> <units>`
                self.add(scrapped, self.sim.tasks[int(parts[2][1:]) - 1].lot.item, int(parts[3]))
            elif parts[1] == "FOUND":
                self.add(found, self.sim.lots[int(parts[3][1:]) - 1].item, 1)
        return scrapped, found

    def report(self):
        sim = self.sim
        scrapped, found = self.event_counts()
        rows = []
        for item in sorted(sim.items):
            lots = sim.lots_of(item)
            received = sum(self.created[lot] for lot in lots if lot in self.received)
            added = sum(self.created[lot] for lot in lots if lot not in self.received) + found.get(item, 0)
            shipped = sum(line.shipped for o in sim.orders for line in o.lines if line.item == item)
            if self.params["lots"] == "ONHAND":
                lots = [lot for lot in lots if lot.qty > 0]
            rows.append((item, received, added, self.allocated.get(item, 0), self.picked.get(item, 0), shipped,
                         scrapped.get(item, 0) + self.scrapped.get(item, 0), len(lots)))
        if self.params["order"] == "SHIPPED":
            rows.sort(key=lambda row: -row[5])  # stable: items with as many shipped units stay in alphabetical order
        return ["FLOW " + " ".join(str(x) for x in row) for row in rows]
