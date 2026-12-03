"""Stock age: at the end, a line `AGE <item> <onhand> <lots> <lot> <age> <old>` per item with units on hand (or per
item), where the age of a lot counts the ticks since its creation (CREATED) or since its last ALLOC event (TOUCHED),
lot is its oldest lot with units on hand and old the units on hand of its lots older than `old` ticks."""

from ..core_names import lot_name
from ..feature import Feature


class Stockage(Feature):
    NAME = "stockage"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.touched = {}  # lot -> the tick of the last ALLOC event that names it

    def on_alloc(self, task):
        self.touched[task.lot] = self.sim.t

    def age(self, lot):
        since = self.touched.get(lot, lot.received) if self.params["clock"] == "TOUCHED" else lot.received
        return self.sim.t - since

    def report(self):
        lines = []
        for item in sorted(self.sim.items):
            lots = [lot for lot in self.sim.lots_of(item) if lot.qty > 0]
            if not lots:
                if self.params["items"] == "ALL":
                    lines.append(f"AGE {item} 0 0 - - 0")
                continue
            oldest = max(lots, key=lambda lot: (self.age(lot), -lot.number))
            old = sum(lot.qty for lot in lots if self.age(lot) > self.params["old"])
            lines.append(f"AGE {item} {sum(lot.qty for lot in lots)} {len(lots)} {lot_name(oldest)} "
                         f"{self.age(oldest)} {old}")
        return lines
