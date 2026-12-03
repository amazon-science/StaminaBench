"""Merge: a MERGE command moves the units on hand of the lots of an item that have no task (SKIP), or whose waiting
tasks are dropped first (DROP), into a new lot (NEW) or into the oldest of them (OLDEST)."""

from ..core_names import PICKING, WAITING, lot_name
from ..feature import Feature


class Merge(Feature):
    NAME = "merge"
    COMMANDS = ("MERGE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.merges = 0  # MERGED events
        self.lots = 0  # lots merged
        self.units = 0  # units merged

    def held_back(self, lot):
        """Whether a rule of another feature keeps `lot` from being merged."""
        sim = self.sim
        expiry, quarantine, putaway = sim.feature("expiry"), sim.feature("quarantine"), sim.feature("putaway")
        locks, reserve = sim.feature("locks"), sim.feature("reserve")
        recall, inbound = sim.feature("recall"), sim.feature("inbound")
        return ((expiry is not None and lot in expiry.expired)
                or (quarantine is not None and (lot in quarantine.until or lot in quarantine.failed))
                or (putaway is not None and lot in putaway.unstored)
                or (locks is not None and lot in locks.locked)
                or (reserve is not None and reserve.held(lot) > 0)
                or (recall is not None and lot in recall.recalled)
                or (inbound is not None and lot in inbound.expected))

    def mergeable(self, lot):
        tasks = [task for task in self.sim.tasks if task.lot is lot and task.state in (WAITING, PICKING)]
        if lot.qty == 0 or any(task.state == PICKING for task in tasks):
            return False
        if tasks and self.params["tasks"] == "SKIP":
            return False
        return not self.held_back(lot)

    def command(self, name, fields):
        sim = self.sim
        item = fields["item"]
        lots = [lot for lot in sim.lots_of(item) if self.mergeable(lot)]
        if len(lots) < 2:
            sim.emit("MERGE_FAILED", item)
            return
        for task in [task for task in sim.tasks if task.lot in lots and task.state == WAITING]:
            sim.drop_task(task)
        units = sum(lot.qty for lot in lots)
        for lot in lots:
            lot.qty = 0
        if self.params["into"] == "NEW":
            target = sim.new_lot(item, units)
        else:
            target = lots[0]
            target.qty = units
        expiry = sim.feature("expiry")
        if expiry is not None:
            ticks = [expiry.exp[lot] for lot in lots if lot in expiry.exp]
            if ticks:
                expiry.exp[target] = min(ticks)
        self.merges += 1
        self.lots += len(lots)
        self.units += units
        sim.emit("MERGED", lot_name(target), item, units, len(lots))

    def report(self):
        return [f"MERGES {self.merges} {self.lots} {self.units}"]
