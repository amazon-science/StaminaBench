"""Expiry: a lot received with the key `exp` expires at that tick: its free units are scrapped and it is never used
again."""

from ..core_names import WAITING, lot_name
from ..feature import Feature


class Expiry(Feature):
    NAME = "expiry"
    RECEIVE_KEYS = ("exp",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.exp = {}  # lot -> the tick at which it expires
        self.expired = set()
        self.scrapped = {}  # item -> units scrapped by expiry

    def on_receive(self, lot, fields):
        if "exp" in fields:
            self.exp[lot] = int(fields["exp"])

    def usable(self, lot, line):
        return lot not in self.expired

    def on_step(self, step):
        if step != "COMPLETION":
            return
        sim = self.sim
        for lot in sim.lots:
            if self.exp.get(lot) != sim.t:
                continue
            self.expired.add(lot)
            if self.params["waiting"] == "DROP":
                for task in sim.tasks:
                    if task.lot is lot and task.state == WAITING:
                        sim.drop_task(task)
            units = lot.free()
            lot.qty -= units
            self.scrapped[lot.item] = self.scrapped.get(lot.item, 0) + units
            sim.emit("EXPIRE", lot_name(lot), units)

    def item_fields(self, item):
        return [self.scrapped.get(item, 0)]
