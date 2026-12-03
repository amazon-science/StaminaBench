"""Damage: a DAMAGE command loses units of a lot: its free units, and by a parameter the units of its waiting tasks,
which are dropped."""

from ..core_names import WAITING
from ..feature import Feature


class Damage(Feature):
    NAME = "damage"
    COMMANDS = ("DAMAGE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.lost = {}  # item -> units lost to damage

    def drop_key(self, task):
        if self.params["drop"] == "LOW":
            return (-task.order.prio, -task.number)
        return (-task.number,)

    def command(self, name, fields):
        sim = self.sim
        number, qty = int(fields["lot"]), int(fields["qty"])
        if not 1 <= number <= len(sim.lots):
            sim.emit("DAMAGE_FAILED", f"L{number}")
            return
        lot = sim.lots[number - 1]
        if self.params["short"] == "DROP":
            waiting = [task for task in sim.tasks if task.lot is lot and task.state == WAITING]
            for task in sorted(waiting, key=self.drop_key):
                if lot.free() >= qty:
                    break
                sim.drop_task(task)
        units = min(qty, lot.free())
        if units == 0:
            sim.emit("DAMAGE_FAILED", f"L{number}")
            return
        lot.qty -= units
        self.lost[lot.item] = self.lost.get(lot.item, 0) + units
        sim.emit("DAMAGED", f"L{number}", units)

    def item_fields(self, item):
        return [self.lost.get(item, 0)]
