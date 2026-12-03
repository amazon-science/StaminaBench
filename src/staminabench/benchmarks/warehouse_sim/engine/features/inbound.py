"""Inbound: an EXPECT command creates a lot that is expected until its eta. Lines take its units as those of any lot,
in lot order (ORDER) or after the lots that are not expected (LAST), and lines of any order (ALL) or of orders of
priority 1 only (URGENT); no picker takes a task of an expected lot."""

from ..core_names import lot_name
from ..feature import Feature


class Inbound(Feature):
    NAME = "inbound"
    COMMANDS = ("EXPECT",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.expected = {}  # lot -> the tick at which it arrives, until it arrives

    def command(self, name, fields):
        sim = self.sim
        lot = sim.new_lot(fields["item"], int(fields["qty"]))
        self.expected[lot] = int(fields["eta"])
        sim.emit("EXPECT", lot_name(lot), lot.item, lot.qty, fields["eta"])

    def before_step(self, step):
        if step != "COMMANDS":
            return
        sim = self.sim
        for lot in [lot for lot, eta in self.expected.items() if eta == sim.t]:  # in lot number order
            del self.expected[lot]
            sim.emit("ARRIVE", lot_name(lot))

    def usable(self, lot, line):
        return lot not in self.expected or self.params["who"] == "ALL" or line.order.prio == 1

    def taking_lots(self, line, lots):
        if self.params["use"] == "ORDER":
            return lots
        return [lot for lot in lots if lot not in self.expected] + [lot for lot in lots if lot in self.expected]

    def can_take(self, picker, task):
        return task.lot not in self.expected

    def item_fields(self, item):
        return [sum(lot.qty for lot in self.expected if lot.item == item)]
