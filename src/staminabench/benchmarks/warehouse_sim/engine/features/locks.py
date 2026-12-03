"""Locks: LOCK and UNLOCK commands; a locked lot offers nothing, and its waiting tasks are dropped, kept or frozen."""

from ..core_names import WAITING
from ..feature import Feature


class Locks(Feature):
    NAME = "locks"
    COMMANDS = ("LOCK", "UNLOCK")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.locked = set()

    def command(self, name, fields):
        sim = self.sim
        number = int(fields["lot"])
        lot = sim.lots[number - 1] if 1 <= number <= len(sim.lots) else None
        written = f"L{number}"
        if name == "UNLOCK":
            if lot not in self.locked:
                sim.emit("UNLOCK_FAILED", written)
                return
            self.locked.discard(lot)
            sim.emit("UNLOCKED", written)
            return
        if lot is None or lot in self.locked:
            sim.emit("LOCK_FAILED", written)
            return
        self.locked.add(lot)
        sim.emit("LOCKED", written)
        if self.params["waiting"] == "DROP":
            for task in sim.tasks:
                if task.lot is lot and task.state == WAITING:
                    sim.drop_task(task)

    def usable(self, lot, line):
        return lot not in self.locked

    def can_take(self, picker, task):
        return self.params["waiting"] != "FREEZE" or task.lot not in self.locked

    def item_fields(self, item):
        return [sum(lot.qty for lot in self.locked if lot.item == item)]
