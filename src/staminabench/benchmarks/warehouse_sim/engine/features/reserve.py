"""Reserve: a RESERVE command holds free units of an item for an order name; the lots offer them to no other order
until the order takes them, terminates, or the hold ends."""

from dataclasses import dataclass, field
from typing import Dict

from ..core_names import TERMINATED
from ..feature import Feature


@dataclass(eq=False)
class Reservation:
    name: str  # the name of its order, which may not be placed yet
    item: str
    ends: int  # the tick at which its hold ends
    held: Dict = field(default_factory=dict)  # lot -> the units it holds there, 1 or more


class Reserve(Feature):
    NAME = "reserve"
    COMMANDS = ("RESERVE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.reservations = []  # those that have not ended, in the order of their commands

    def held(self, lot, other_than=None):
        return sum(r.held.get(lot, 0) for r in self.reservations if r.name != other_than)

    def unheld(self, lot):
        return lot.free() - self.held(lot)

    def expired(self, lot):
        expiry = self.sim.feature("expiry")
        return expiry is not None and lot in expiry.expired

    def recalled(self, lot):
        recall = self.sim.feature("recall")
        return recall is not None and lot in recall.recalled

    def command(self, name, fields):
        sim = self.sim
        who, item, qty = fields["for"], fields["item"], int(fields["qty"])
        order = sim.by_name.get(who)
        lots = sorted((lot for lot in sim.lots_of(item) if self.unheld(lot) > 0 and not self.expired(lot) and not self.recalled(lot)),
                      key=lambda lot: lot.number, reverse=self.params["split"] == "LAST")
        units = sum(self.unheld(lot) for lot in lots)
        if ((order is not None and (order.state in TERMINATED or all(line.item != item for line in order.lines)))
                or any(r.name == who and r.item == item for r in self.reservations)
                or units == 0 or (self.params["short"] == "FAIL" and units < qty)):
            sim.emit("RESERVE_FAILED", who, item)
            return
        reservation = Reservation(who, item, sim.t + self.params["hold"])
        units = min(units, qty)
        for lot in lots:
            k = min(units, self.unheld(lot))
            if k > 0:
                reservation.held[lot] = k
                units -= k
        self.reservations.append(reservation)
        sim.emit("RESERVED", who, item, sum(reservation.held.values()))

    def offer(self, lot, line, units):
        return max(0, units - self.held(lot, other_than=line.order.name))

    def on_alloc(self, task):
        for r in self.reservations:
            if r.name == task.order.name and task.lot in r.held:
                r.held[task.lot] -= min(task.units, r.held[task.lot])
                if r.held[task.lot] == 0:
                    del r.held[task.lot]
        self.reservations = [r for r in self.reservations if r.held]

    def on_terminate(self, order):
        self.reservations = [r for r in self.reservations if r.name != order.name]

    def on_step(self, step):
        if step != "COMPLETION":
            return
        sim = self.sim
        for lot in sim.lots:  # a lot that expired holds no unit: its free units were scrapped
            excess = self.held(lot) - lot.free()
            for r in reversed(self.reservations):
                if excess <= 0:
                    break
                k = min(excess, r.held.get(lot, 0))
                if k > 0:
                    r.held[lot] -= k
                    excess -= k
                    if r.held[lot] == 0:
                        del r.held[lot]
        self.reservations = [r for r in self.reservations if r.held]
        for r in [r for r in self.reservations if r.ends == sim.t]:
            self.reservations.remove(r)
            sim.emit("EXPIRED_RESERVE", r.name, r.item, sum(r.held.values()))

    def item_fields(self, item):
        return [sum(self.held(lot) for lot in self.sim.lots_of(item))]
